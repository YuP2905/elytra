"""Logger that works together with progress bars.

可以和进度条同时使用的日志.
"""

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

# ANSI escape sequences for the terminal.
# 终端使用的 ANSI 颜色代码.
LEVEL_COLORS = {
    "DEBUG": "\033[36m",
    "INFO": "\033[32m",
    "WARNING": "\033[33m",
    "ERROR": "\033[31m",
    "CRITICAL": "\033[91m",
}
RESET_COLOR = "\033[0m"
# Deletes everything below the cursor.
# 清除光标以下的全部内容.
CLEAR_BELOW = "\033[J"


class LevelPrefixFormatter(logging.Formatter):
    """Format a record as ``INFO:     message``.

    把日志格式化为 ``INFO:     message``.

    Args:
        use_colors: Whether to color the level name when stderr is a terminal.
            Keep it off for log files.
            stderr 是终端时, 是否给级别名称加颜色. 写入日志文件时不要启用.
    """

    def __init__(self, use_colors: bool = False) -> None:
        super().__init__()
        self.use_colors = use_colors

    @override
    def format(self, record: "LogRecord") -> str:
        level_name = record.levelname
        # Align to CRITICAL before inserting ANSI escape sequences.
        # 在加入 ANSI 颜色代码之前, 按 CRITICAL 的长度对齐.
        separator = " " * (8 - len(level_name))
        color = LEVEL_COLORS.get(level_name)

        if self.use_colors and sys.stderr.isatty() and color is not None:
            level_name = f"{color}{level_name}{RESET_COLOR}"

        return f"{level_name}:{separator} {super().format(record)}"


class TqdmHandler(logging.Handler):
    """Write log messages above the progress bars instead of through them.

    把日志写在进度条上方, 不打乱进度条.
    """

    @override
    def emit(self, record: "LogRecord") -> None:
        try:
            message = self.format(record)
            if sys.stderr.isatty():
                # Bars of parallel simulations leave text behind when one of them
                # closes. tqdm draws the others again after the message.
                # 并行模拟中一个进度条关闭时, 其他进度条会留下残余文字. 输出日志后,
                # tqdm 会重新绘制它们.
                message = f"\r{CLEAR_BELOW}{message}"
            tqdm.write(message, file=sys.stderr)
        except Exception:
            self.handleError(record)


logger = logging.getLogger("elytra_component")
logger.setLevel(logging.DEBUG)
# Otherwise the root logger could show every message again.
# 否则 root logger 可能会再显示一次每条日志.
logger.propagate = False

if not logger.handlers:
    log_handler = TqdmHandler()
    log_handler.setFormatter(LevelPrefixFormatter(use_colors=True))
    logger.addHandler(log_handler)
