from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
import logging
import os
from pathlib import Path
import re
import sys
from time import sleep
from typing import (
    Generator,
    List,
    NoReturn,
    Optional,
    Tuple,
)

import pytest
from tqdm import tqdm

from elytra_component.honeybee.core.engine import delete_paths, run_engine
from elytra_component.logger import logger

TWO_DAYS = "print('day'); print('detail'); print('day')"


def _count_days(bar: "tqdm[NoReturn]", line: str) -> Tuple[int, str]:
    bar.n += line.count("day")
    return logging.DEBUG if line == "detail" else logging.INFO, line


def _run(
    code: str,
    folder: Path,
    *,
    silent: bool = False,
    leave: Optional[bool] = None,
) -> Optional[str]:
    # Like a real engine, this is another program that prints a text.
    return run_engine(
        "Engine",
        [sys.executable, "-c", code],
        folder,
        "day",
        _count_days,
        total=2,
        silent=silent,
        leave=leave,
    )


@pytest.fixture
def debug_level() -> Generator[None]:
    logger.setLevel(logging.DEBUG)
    yield
    logger.setLevel(logging.INFO)


def test_run_shows_a_bar_and_messages(
    tmp_path: Path,
    capfd: pytest.CaptureFixture[str],
) -> None:
    assert _run(TWO_DAYS, tmp_path) is None

    err = capfd.readouterr().err
    assert "0/2" in err
    assert "2/2" in err
    assert f"INFO:     Engine started: {tmp_path}" in err
    assert err.count("INFO:     Engine: day\n") == 2
    assert "INFO:     Engine finished" in err
    assert "detail" not in err


def test_messages_appear_while_the_engine_runs(tmp_path: Path) -> None:
    # The engine only succeeds if its first line is in the log before it ends.
    engine = (
        "import pathlib, time\n"
        + "print('day', flush=True)\n"
        + "end = time.time() + 5\n"
        + "while 'Engine: day' not in pathlib.Path('log.txt').read_text():\n"
        + "    if time.time() > end:\n"
        + "        raise SystemExit('The message was late.')\n"
        + "    time.sleep(0.01)\n"
    )
    log_file = logging.FileHandler(tmp_path / "log.txt")
    logger.addHandler(log_file)
    try:
        assert _run(engine, tmp_path) is None
    finally:
        logger.removeHandler(log_file)
        log_file.close()


@pytest.mark.parametrize("silent", [False, True])
def test_failed_run_returns_the_text(
    silent: bool,
    tmp_path: Path,
    capfd: pytest.CaptureFixture[str],
) -> None:
    text = _run(
        "print('day', flush=True); raise SystemExit('reason')",
        tmp_path,
        silent=silent,
    )

    assert text is not None
    assert text.splitlines() == ["day", "reason"]
    err = capfd.readouterr().err
    assert "1/2" in err
    assert "ERROR:    Engine failed" in err


def test_silent_run_only_shows_the_bar(
    tmp_path: Path,
    capfd: pytest.CaptureFixture[str],
    debug_level: None,
) -> None:
    assert _run(TWO_DAYS, tmp_path, silent=True) is None

    err = capfd.readouterr().err
    assert "2/2" in err
    assert "INFO" not in err
    assert "DEBUG" not in err


def test_debug_messages_contain_everything(
    tmp_path: Path,
    capfd: pytest.CaptureFixture[str],
    debug_level: None,
) -> None:
    _run(TWO_DAYS, tmp_path)

    err = capfd.readouterr().err
    assert err.count("INFO:     Engine: day\n") == 2
    assert err.count("DEBUG:    Engine: detail\n") == 1


@pytest.mark.parametrize("width", [60, 120])
def test_bar_is_as_wide_as_the_terminal(
    width: int,
    tmp_path: Path,
    capfd: pytest.CaptureFixture[str],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    def terminal_shape(_stream: object) -> Tuple[int, int]:
        return width, 24

    monkeypatch.setattr("tqdm.std._screen_shape_wrapper", lambda: terminal_shape)
    _run(TWO_DAYS, tmp_path)

    bars: List[str] = re.findall(
        r"Engine: 100%[^\r\n]*",
        capfd.readouterr().err,
    )
    assert len(bars[-1].rstrip()) == width


@pytest.mark.parametrize(
    ("leave", "is_left"),
    [(None, False), (False, False), (True, True)],
)
def test_finished_bar_inside_another_bar(
    leave: Optional[bool],
    is_left: bool,
    tmp_path: Path,
    capfd: pytest.CaptureFixture[str],
) -> None:
    with tqdm(total=1, desc="Models"):
        _run(TWO_DAYS, tmp_path, leave=leave)

    left_bar = re.search(r"Engine: 100%[^\r\n\033]*\n", capfd.readouterr().err)
    assert (left_bar is not None) == is_left


def test_progress_can_come_from_a_result_file(
    tmp_path: Path,
    capfd: pytest.CaptureFixture[str],
) -> None:
    def follow(bar: "tqdm[NoReturn]") -> Optional[str]:
        if not (tmp_path / "result").is_file():
            return None
        bar.n = 1
        return "first day"

    run_engine(
        "Engine",
        [sys.executable, "-c", f"open('result', 'w').close(); {TWO_DAYS}"],
        tmp_path,
        "day",
        lambda _bar, line: (logging.DEBUG, line),
        total=2,
        follow=follow,
    )

    err = capfd.readouterr().err
    assert "1/2" in err
    assert "INFO:     Engine: first day\n" in err
    assert "Engine: day" not in err


@pytest.mark.parametrize(
    ("text", "result"),
    [("success", None), ("reason", "reason")],
)
def test_steps_without_an_exit_code(
    text: str,
    result: Optional[str],
    tmp_path: Path,
    capfd: pytest.CaptureFixture[str],
) -> None:
    assert result == run_engine(
        "Engine",
        [sys.executable, "-c", f"print({text!r})"],
        tmp_path,
        None,
        _count_days,
        success_text="success",
    )

    # The time that is left is unknown, because the steps take different times.
    assert re.search(r"/1 \[00:0\d\]", capfd.readouterr().err) is not None


@pytest.mark.skipif(
    os.name != "nt",
    reason="On Linux, the terminal sends Ctrl+C to all programs.",
)
def test_interrupted_run_stops_all_programs(tmp_path: Path) -> None:
    # The engine starts another program, which would create a file after a second.
    program = "import time; time.sleep(1); open('survived', 'w')"
    engine = (
        "import subprocess, sys\n"
        + f"program = subprocess.Popen([sys.executable, '-c', {program!r}])\n"
        + "print('day', flush=True)\n"
        + "program.wait()\n"
    )

    def interrupt(_bar: "tqdm[NoReturn]", _line: str) -> Tuple[int, str]:
        raise KeyboardInterrupt

    with pytest.raises(KeyboardInterrupt):
        run_engine(
            "Engine",
            [sys.executable, "-c", engine],
            tmp_path,
            "day",
            interrupt,
        )

    sleep(1.5)
    assert not (tmp_path / "survived").exists()


def test_file_in_use_does_not_stop_the_clean_up(tmp_path: Path) -> None:
    folder = tmp_path / "steps"
    folder.mkdir()
    files = [folder / "open.txt", tmp_path / "open.txt", tmp_path / "closed.txt"]
    for file in files:
        file.touch()

    with files[0].open(), files[1].open():
        delete_paths([folder, tmp_path / "missing.txt", *files[1:]])

    assert not files[2].exists()


def test_engines_can_run_in_several_threads(
    tmp_path: Path,
    capfd: pytest.CaptureFixture[str],
) -> None:
    codes = [TWO_DAYS, "raise SystemExit('reason')", TWO_DAYS]
    with ThreadPoolExecutor(3) as pool:
        runs = [pool.submit(_run, code, tmp_path) for code in codes]

    assert [run.result() for run in runs] == [None, "reason", None]
    assert capfd.readouterr().err.count("Engine finished") == 2
