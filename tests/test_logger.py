from __future__ import annotations

from io import StringIO
import logging
from pathlib import Path
import sys

import pytest
from tqdm import tqdm

from elytra_component.logger import LevelPrefixFormatter, logger


def test_message_is_written_above_a_progress_bar(
    capfd: pytest.CaptureFixture[str],
) -> None:
    with tqdm(total=2, desc="Models"):
        logger.info("text")

    before, after = capfd.readouterr().err.split("INFO:     text\n")
    # The bar is removed, and drawn again below the message.
    assert before.endswith(" \r")
    assert "Models" in after


def test_colors_are_only_used_in_a_terminal(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    terminal = StringIO()
    monkeypatch.setattr(terminal, "isatty", lambda: True)
    monkeypatch.setattr(sys, "stderr", terminal)
    log_file = tmp_path / "simulation.log"
    file_handler = logging.FileHandler(log_file, encoding="utf-8")
    file_handler.setFormatter(LevelPrefixFormatter())

    logger.addHandler(file_handler)
    try:
        logger.warning("text")
    finally:
        logger.removeHandler(file_handler)
        file_handler.close()

    assert "\033[33mWARNING\033[0m:  text\n" in terminal.getvalue()
    assert log_file.read_text(encoding="utf-8") == "WARNING:  text\n"
