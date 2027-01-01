"""Colors of the Ladybug color sets.

Ladybug 配色的颜色.
"""

from __future__ import annotations
from typing import (
    Tuple,
    cast,
    get_args,
)

from ladybug.color import Colorset

from .typing import LadybugColorSetName

def get_ladybug_color_hexes(
    colorset_name: LadybugColorSetName,
) -> Tuple[str, ...]:
    """Return hex colors from a Ladybug color set.

    返回 Ladybug 配色的十六进制颜色.

    Args:
        colorset_name: Ladybug color set name.
            Ladybug 配色的名称.

    Returns:
        Hex colors ordered by the Ladybug color set.
        十六进制颜色, 顺序和 Ladybug 配色相同.
    """

    colorset_names = cast(
        Tuple[LadybugColorSetName, ...],
        get_args(LadybugColorSetName),
    )
    # Ladybug selects a color set by its number. The names are in the same order.
    # Ladybug 用编号选择配色, 这里的名称顺序和编号一致.
    cs_index = colorset_names.index(colorset_name)
    cs = Colorset()[cs_index]
    hex_colors = tuple(
        c.to_hex()
        for c in cs
    )
    return hex_colors
