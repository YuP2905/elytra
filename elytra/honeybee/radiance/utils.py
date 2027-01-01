"""Radiance parameter values, and readers that several modules use.

Radiance 参数值, 以及多个模块共用的读取函数.
"""

from __future__ import annotations
from pathlib import Path
from typing import (
    Dict,
    Union,
    cast,
    TYPE_CHECKING,
)
if TYPE_CHECKING:
    from os import PathLike
    from numpy.typing import NDArray
    from .typing import (
        RadianceOptionTuple,
        RadianceOptionValues,
    )

import numpy as np

def option_values(
    option_map: Dict[str, "RadianceOptionTuple"],
    detail_level: int,
) -> "RadianceOptionValues":
    """Return Radiance option values for a detail level.

    返回一种精度对应的 Radiance 参数值.

    Args:
        option_map: Option values grouped by Radiance option name.
            每个 Radiance 参数在三种精度下的值.
        detail_level: Detail level index. 0: low, 1: medium, 2: high.
            精度序号. 0: low, 1: medium, 2: high.

    Returns:
        Option names mapped to the selected values.
        以参数名称为键, 值为选中的参数值.
    """
    return {
        option_name: values[detail_level]
        for option_name, values in option_map.items()
    }

def load_npy(
    npy_file: Union[str, "PathLike[str]"],
) -> "NDArray[np.float32]":
    """Load one Radiance result matrix from a ``.npy`` file.

    从 ``.npy`` 文件读取一个 Radiance 结果矩阵.

    Args:
        npy_file: Radiance annual result matrix file.
            Radiance 的全年结果矩阵文件.

    Returns:
        Float32 matrix with shape ``(sensor_count, timestep_count)``.
        float32 矩阵, 形状为 ``(sensor_count, timestep_count)``.
    """
    npy_file = Path(npy_file)
    if not npy_file.is_file() or npy_file.suffix.lower() != ".npy":
        raise ValueError(
            f"Invalid annual illuminance npy file: {npy_file}"
        )
    array = cast(
        "NDArray[np.float32]",
        np.load(Path(npy_file))
    )
    if array.ndim != 2:
        raise ValueError(
            "Result npy must have shape "
            f"(sensor_count, timestep_count). Got {array.shape}."
        )
    return cast(
        "NDArray[np.float32]",
        np.asarray(
            array,
            dtype=np.float32,
        ),
    )


def load_sun_up_hours(
    sun_up_hours_file: Union[str, "PathLike[str]"],
) -> "NDArray[np.int64]":
    """Load sun-up HOY indices from annual daylight results.

    读取全年采光结果里有阳光的小时 (HOY).

    Args:
        sun_up_hours_file: Annual daylight ``sun-up-hours.txt`` file.
            全年采光结果里的 ``sun-up-hours.txt`` 文件.

    Returns:
        Integer HOY indices represented by annual daylight result columns.
        全年采光结果的每一列对应全年第几小时, 整数.
    """
    values = np.loadtxt(
        Path(sun_up_hours_file),
        dtype=np.float64,
    )
    if values.ndim != 1:
        raise ValueError(
            f"Sun-up hours must be a 1D vector. Got {values.shape}."
        )

    # The file contains the middle of each hour, so 7.5 belongs to hour 7.
    # 文件里是每小时的中点, 所以 7.5 对应第 7 小时.
    indices = np.floor(values).astype(np.int64)
    if np.any(indices < 0) or np.any(indices >= 8760):
        raise ValueError(
            "Sun-up hour indices must be between 0 and 8759."
        )
    return cast(
        "NDArray[np.int64]",
        indices,
    )
