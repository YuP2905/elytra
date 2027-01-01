"""Default settings of the Ladybug part.

Ladybug 部分的默认设置.
"""

from __future__ import annotations
from typing import Final

from dataclasses import dataclass

#! Here, using ladybug's epw map is a temporary solution
#! until I have my own map(YupengHub/map)
#! 暂时使用 Ladybug 的 EPW 地图, 以后换成自己的地图 (YupengHub/map).
_DEFAULT_EPW_MAP_URL = "https://www.ladybug.tools/epwmap/"


@dataclass(frozen=True, slots=True)
class LadybugConfig:
    """Default settings of the Ladybug part.

    Ladybug 部分的默认设置.
    """

    DEFAULT_EPW_MAP_URL: Final[str]


LADYBUG_CONFIG = LadybugConfig(
    DEFAULT_EPW_MAP_URL = _DEFAULT_EPW_MAP_URL,
)
