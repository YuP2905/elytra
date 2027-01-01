"""Run an engine as a separate program, with a progress bar and log messages.

以独立程序运行引擎, 并显示进度条和日志.
"""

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
# 每隔多少秒查看一次引擎的输出, 和 tqdm 相同.
_INTERVAL = 0.1
# Bar without a speed and a remaining time.
# 不显示速度和剩余时间的进度条.
_STEP_BAR = "{l_bar}{bar}| {n_fmt}/{total_fmt} [{elapsed}{postfix}]"


class _NewLines:
    """Read the lines that a running program adds to a file.

    读取运行中的程序往文件里新增的行.

    Args:
        file: Text file. It does not have to exist yet.
            文本文件, 可以还不存在.
    """

    def __init__(self, file: Path) -> None:
        self._file = file
        self._position = 0

    def read(self, is_finished: bool) -> List[str]:
        """Return the lines that were added since the last call.

        返回上次调用之后新增的行.

        Args:
            is_finished: Whether the program has stopped. Before that, the last
                line can be incomplete, so it is left for the next call.
                程序是否已经结束. 结束之前最后一行可能不完整, 留到下次调用再读.

        Returns:
            New lines without the empty ones.
            新增的行, 不含空行.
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

    启动引擎, 本程序被中断时同时停止引擎.

    Args:
        command: Program and its arguments.
            程序和它的参数.
        folder: Folder in which the engine runs.
            引擎运行时所在的文件夹.
        output_file: File that receives everything that the engine prints.
            保存引擎全部输出的文件.
        environment: Environment variables, or ``None`` for those of this program.
            环境变量, ``None`` 表示沿用本程序的环境变量.

    Returns:
        Iterator context with the running engine.
        上下文管理器, 提供运行中的引擎进程.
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
            # OpenStudio 和 recipe 会启动其他程序, 只停止它们本身时, 这些程序会继续运行.
            # Linux 的终端会把 Ctrl+C 发给所有程序.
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

    以独立程序运行引擎, 并实时显示进度和输出.

    Args:
        name: Name of the engine in the progress bar and in the log.
            进度条和日志里显示的引擎名称.
        command: Program and its arguments.
            程序和它的参数.
        folder: Folder in which the engine runs.
            引擎运行时所在的文件夹.
        unit: Name of what the progress bar counts, or ``None`` for steps that take
            very different times, so that a remaining time would be wrong.
            进度条的计数单位. ``None`` 表示各步骤耗时差别很大, 因此不显示剩余时间.
        read_line: Function that updates the progress bar for a line of text. It
            returns the message for the log and its level, DEBUG for a detail.
            根据一行输出更新进度条的函数, 返回日志级别和日志内容, 细节用 DEBUG.
        total: Number at which the progress bar is full.
            进度条的总数.
        follow: Function that updates the progress bar without a line of text, if the
            engine prints its text only at the end. It is called again and again, and
            can return a message for the log.
            不靠引擎输出来更新进度条的函数, 用于结束后才输出文字的引擎.
            运行期间会反复调用, 可以返回一条日志.
        success_text: Text that the engine prints only if it succeeds, if its exit
            code does not report a failure.
            引擎只在成功时输出的文字, 用于退出码不能反映失败的引擎.
        environment: Environment variables, or ``None`` for those of this program.
            环境变量, ``None`` 表示沿用本程序的环境变量.
        silent: Whether to keep the messages of the run out of the log. The progress
            bar and an error are always shown.
            是否隐藏运行中的日志. 进度条和错误始终显示.
        leave: Whether the finished progress bar stays. ``None`` removes it only if
            it is inside another progress bar.
            完成后是否保留进度条. ``None`` 表示只有嵌套在另一个进度条里时才移除.

    Returns:
        ``None`` if the engine succeeds, otherwise the text that it printed.
        成功时为 ``None``, 失败时为引擎输出的全部文字.
    """
    def log(level: int, message: str) -> None:
        if not silent:
            logger.log(level, message)

    log(logging.INFO, f"{name} started: {folder}")
    start = perf_counter()
    has_succeeded = success_text is None

    # The engine writes to a file and not to a pipe: a pipe blocks the engine when
    # it is full, and would need a thread that empties it.
    # 引擎的输出写入文件, 不用管道: 管道写满后会阻塞引擎, 还需要一个线程来读取.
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

    删除引擎结束后不再需要的文件和文件夹. 仍被其他程序占用的会保留,
    已经完成的模拟不能因此失败.

    Args:
        paths: Files and folders. They do not have to exist.
            文件和文件夹, 可以不存在.

    Returns:
        None.
    """
    for path in paths:
        if path.is_dir():
            rmtree(path, ignore_errors=True)
        else:
            with suppress(OSError):
                path.unlink()
