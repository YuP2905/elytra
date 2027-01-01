from __future__ import annotations
from typing import (
    Callable,
    Dict,
    Generator,
    Iterable,
    List,
    NoReturn,
    Optional,
    Sequence,
    Tuple,
)

from contextlib import contextmanager, suppress
from datetime import timedelta
from pathlib import Path
from shutil import rmtree
from tempfile import TemporaryDirectory
from time import perf_counter
from tqdm import tqdm

import logging
import os
import subprocess

from ...logger import logger

# Seconds between two looks at the text of a running engine, the same as in tqdm.
_INTERVAL = 0.1
# Bar without a speed and a remaining time.
_STEP_BAR = "{l_bar}{bar}| {n_fmt}/{total_fmt} [{elapsed}{postfix}]"


class _NewLines:
    """Read the lines that a running program adds to a file.

    Args:
        file: Text file. It does not have to exist yet.
    """

    def __init__(self, file: Path) -> None:
        self._file = file
        self._position = 0

    def read(self, is_finished: bool) -> List[str]:
        """Return the lines that were added since the last call.

        Args:
            is_finished: Whether the program has stopped. Before that, the last
                line can be incomplete, so it is left for the next call.

        Returns:
            New lines without the empty ones.
        """
        if not self._file.is_file():
            return []

        with self._file.open("rb") as file:
            file.seek(self._position)
            text = file.read()
        if not is_finished:
            text = text[:text.rfind(b"\n") + 1]
        self._position += len(text)

        return [
            line
            for line in text.decode("utf-8", errors="replace").splitlines()
            if line.strip() != ""
        ]


@contextmanager
def _engine_process(
    command: Sequence[str],
    folder: Path,
    output_file: Path,
    environment: Optional[Dict[str, str]],
) -> Generator["subprocess.Popen[bytes]"]:
    """Start an engine, and stop it if this program is interrupted.

    Args:
        command: Program and its arguments.
        folder: Folder in which the engine runs.
        output_file: File that receives everything that the engine prints.
        environment: Environment variables, or ``None`` for those of this program.

    Returns:
        Iterator context with the running engine.
    """
    with (
        output_file.open("wb") as output,
        subprocess.Popen(
            command,
            cwd=folder,
            env=environment,
            stdin=subprocess.DEVNULL,
            stdout=output,
            stderr=subprocess.STDOUT,
        ) as process,
    ):
        try:
            yield process
        except BaseException:
            # OpenStudio and the recipes start other programs, which would go on
            # without them. On Linux, the terminal sends Ctrl+C to all of them.
            if os.name == "nt":
                subprocess.run(
                    ["taskkill", "/F", "/T", "/PID", str(process.pid)],
                    capture_output=True,
                )
            else:
                process.kill()
            raise


def run_engine(
    name: str,
    command: Sequence[str],
    folder: Path,
    unit: Optional[str],
    read_line: Callable[["tqdm[NoReturn]", str], Tuple[int, str]],
    *,
    total: int = 1,
    follow: Optional[Callable[["tqdm[NoReturn]"], Optional[str]]] = None,
    success_text: Optional[str] = None,
    environment: Optional[Dict[str, str]] = None,
    silent: bool = False,
    leave: Optional[bool] = None,
) -> Optional[str]:
    """Run an engine as a separate program, and show at once what it does.

    Args:
        name: Name of the engine in the progress bar and in the log.
        command: Program and its arguments.
        folder: Folder in which the engine runs.
        unit: Name of what the progress bar counts, or ``None`` for steps that take
            very different times, so that a remaining time would be wrong.
        read_line: Function that updates the progress bar for a line of text. It
            returns the message for the log and its level, DEBUG for a detail.
        total: Number at which the progress bar is full.
        follow: Function that updates the progress bar without a line of text, if the
            engine prints its text only at the end. It is called again and again, and
            can return a message for the log.
        success_text: Text that the engine prints only if it succeeds, if its exit
            code does not report a failure.
        environment: Environment variables, or ``None`` for those of this program.
        silent: Whether to keep the messages of the run out of the log. The progress
            bar and an error are always shown.
        leave: Whether the finished progress bar stays. ``None`` removes it only if
            it is inside another progress bar.

    Returns:
        ``None`` if the engine succeeds, otherwise the text that it printed.
    """
    def log(level: int, message: str) -> None:
        if not silent:
            logger.log(level, message)

    log(logging.INFO, f"{name} started: {folder}")
    start = perf_counter()
    has_succeeded = success_text is None

    # The engine writes to a file and not to a pipe: a pipe blocks the engine when
    # it is full, and would need a thread that empties it.
    with TemporaryDirectory(ignore_cleanup_errors=True) as temp_folder:
        output_file = Path(temp_folder) / "output.txt"
        output = _NewLines(output_file)

        with (
            _engine_process(command, folder, output_file, environment) as process,
            tqdm(
                desc=name,
                total=total,
                unit=unit or "step",
                bar_format=_STEP_BAR if unit is None else None,
                leave=leave,
                dynamic_ncols=True,
            ) as bar,
        ):
            exit_code: Optional[int] = None
            while exit_code is None:
                try:
                    exit_code = process.wait(_INTERVAL)
                except subprocess.TimeoutExpired:
                    pass

                message = None if follow is None else follow(bar)
                if message is not None:
                    log(logging.INFO, f"{name}: {message}")
                for line in output.read(is_finished=exit_code is not None):
                    level, message = read_line(bar, line)
                    log(level, f"{name}: {message}")
                    if success_text is not None and success_text in line:
                        has_succeeded = True
                bar.refresh()

            has_succeeded = has_succeeded and exit_code == 0
            if has_succeeded:
                bar.n = bar.total or 1
                bar.set_postfix_str()

        time = timedelta(seconds=round(perf_counter() - start))
        if has_succeeded:
            log(logging.INFO, f"{name} finished ({time}): {folder}")
            return None

        logger.error("%s failed (%s): %s", name, time, folder)
        return output_file.read_text(encoding="utf-8", errors="replace").strip()


def delete_paths(
    paths: Iterable[Path],
) -> None:
    """Delete files and folders of a finished engine that nobody needs.

    One that another program still uses stays, because a finished simulation must not
    fail for it.

    Args:
        paths: Files and folders. They do not have to exist.

    Returns:
        None.
    """
    for path in paths:
        if path.is_dir():
            rmtree(path, ignore_errors=True)
        else:
            with suppress(OSError):
                path.unlink()
