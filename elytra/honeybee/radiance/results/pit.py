"""Read the results of the point-in-time recipe.

读取单时刻 recipe 的结果.
"""

from __future__ import annotations

# from pathlib import Path
from typing import (
    Dict,
    Union,
    TYPE_CHECKING,
)

if TYPE_CHECKING:
    from os import PathLike
    import numpy as np
    from numpy.typing import NDArray

    from ..typing import PitResult

from .common import (
    read_res_folder,
)


def read_pit_folder(
    result_folder: Union[str, "PathLike[str]"],
) -> Dict[str, "NDArray[np.float32]"]:
    """Read one point-in-time result folder.

    读取一个单时刻模拟的结果文件夹.

    Args:
        result_folder: Folder containing point-in-time ``.res`` files and
            ``grids_info.json``.
            包含单时刻 ``.res`` 文件和 ``grids_info.json`` 的文件夹.

    Returns:
        Sensor grid identifiers mapped to point-in-time result arrays.
        以传感器网格标识为键, 值为单时刻结果数组.
    """
    return read_res_folder(result_folder)


def read_pit_results(
    result: "PitResult",
) -> Dict[str, "NDArray[np.float32]"]:
    """Read point-in-time simulation results keyed by sensor grid id.

    读取单时刻模拟的全部结果, 以传感器网格标识为键.

    Args:
        result: Return value from ``run_pit_grid``.
            ``run_pit_grid`` 的返回值.

    Returns:
        Sensor grid identifiers mapped to point-in-time result arrays.
        以传感器网格标识为键, 值为单时刻结果数组.
    """
    values: Dict[str, "NDArray[np.float32]"] = {}
    for result_folder in result["results"]:
        for current_grid_id, array in read_pit_folder(result_folder).items():
            if current_grid_id in values:
                raise ValueError(
                    f"Duplicate point-in-time result grid id: {current_grid_id}"
                )
            values[current_grid_id] = array

    return values


def read_pit_grid(
    result: "PitResult",
    grid_id: str,
) -> "NDArray[np.float32]":
    """Read one point-in-time sensor grid result.

    读取一个传感器网格的单时刻结果.

    Args:
        result: Return value from ``run_pit_grid``.
            ``run_pit_grid`` 的返回值.
        grid_id: Sensor grid identifier.
            传感器网格标识.

    Returns:
        Point-in-time result values for the requested sensor grid.
        这个传感器网格的单时刻结果.
    """
    values = read_pit_results(result)
    if grid_id not in values:
        raise KeyError(
            f"Point-in-time result grid was not found: {grid_id}"
        )
    return values[grid_id]
