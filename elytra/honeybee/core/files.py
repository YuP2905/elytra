"""Check the input files of all simulations.

检查所有模拟的输入文件.
"""

from __future__ import annotations
from typing import (
    Union,
    TYPE_CHECKING,
)
if TYPE_CHECKING:
    from os import PathLike

from pathlib import Path


def check_input_file(
    file: Union[str, "PathLike[str]"],
    *suffixes: str,
) -> Path:
    """Check that an input file exists and has the right type.

    检查输入文件是否存在, 类型是否正确.

    Args:
        file: Input file.
            输入文件.
        *suffixes: Allowed file extensions in lower case, for example ``.epw``.
            允许的扩展名, 用小写, 例如 ``.epw``.

    Returns:
        Path of the file.
        文件路径.
    """
    path = Path(file)
    if not path.is_file() or path.suffix.lower() not in suffixes:
        kinds = "/".join(suffix[1:].upper() for suffix in suffixes)
        raise FileNotFoundError(
            f"{kinds} file '{file}' does not exist or is not a valid {kinds} file."
        )
    return path
