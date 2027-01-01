from __future__ import annotations
from typing import (
    override,
    TYPE_CHECKING,
)
if TYPE_CHECKING:
    from logging import LogRecord

from tqdm import tqdm

import logging
import sys

LEVEL_COLORS = {
    "DEBUG": "\033[36m",
    "INFO": "\033[32m",
    "WARNING": "\033[33m",
    "ERROR": "\033[31m",
    "CRITICAL": "\033[91m",
}
RESET_COLOR = "\033[0m"
CLEAR_BELOW = "\033[J"


class LevelPrefixFormatter(logging.Formatter):
    """Format a record as ``INFO:     message``.

    Args:
        use_colors: Whether to color the level name when stderr is a terminal.
            Keep it off for log files.
    """

    def __init__(self, use_colors: bool = False) -> None:
        super().__init__()
        self.use_colors = use_colors

    @override
    def format(self, record: "LogRecord") -> str:
        level_name = record.levelname
        # Align to CRITICAL before inserting ANSI escape sequences.
        separator = " " * (8 - len(level_name))
        color = LEVEL_COLORS.get(level_name)

        if self.use_colors and sys.stderr.isatty() and color is not None:
            level_name = f"{color}{level_name}{RESET_COLOR}"

        return f"{level_name}:{separator} {super().format(record)}"


class TqdmHandler(logging.Handler):
    """Write log messages above the progress bars instead of through them."""

    @override
    def emit(self, record: "LogRecord") -> None:
        try:
            message = self.format(record)
            if sys.stderr.isatty():
                # Bars of parallel simulations leave text behind when one of them
                # closes. tqdm draws the others again after the message.
                message = f"\r{CLEAR_BELOW}{message}"
            tqdm.write(message, file=sys.stderr)
        except Exception:
            self.handleError(record)


logger = logging.getLogger("elytra_component")
logger.setLevel(logging.DEBUG)
logger.propagate = False

if not logger.handlers:
    log_handler = TqdmHandler()
    log_handler.setFormatter(LevelPrefixFormatter(use_colors=True))
    logger.addHandler(log_handler)
