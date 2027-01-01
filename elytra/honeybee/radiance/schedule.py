"""Occupied hours for the daylight metrics.

采光指标的使用时间.
"""

from __future__ import annotations

from os import PathLike
from pathlib import Path
from typing import (
    TYPE_CHECKING,
    cast,
)

from honeybee_energy.lib.schedules import schedule_by_identifier
from honeybee_energy.schedule.fixedinterval import ScheduleFixedInterval
from honeybee_energy.schedule.ruleset import ScheduleRuleset
from ladybug.datacollection import HourlyContinuousCollection
import numpy as np

if TYPE_CHECKING:
    from numpy.typing import NDArray
    from .typing import ScheduleInput

# An hour is occupied if the schedule is at least 0.1, as in the official Grasshopper
# components.
# 时间表的数值达到 0.1 就算使用时间, 和官方 Grasshopper 组件相同.
_OCCUPIED = 0.1


def schedule_array(
    schedule: "ScheduleInput",
) -> "NDArray[np.float32]":
    """Convert a Radiance schedule input to a 8760-value numeric array.

    把各种时间表转换成包含 8760 个数值的数组.

    Args:
        schedule: Schedule identifier, CSV path, Honeybee schedule, Ladybug
            hourly collection, or numeric sequence.
            时间表名称, CSV 路径, Honeybee 时间表, Ladybug 逐时数据或数值序列.

    Returns:
        Float32 schedule array with 8760 values.
        包含 8760 个数值的 float32 数组.
    """
    if isinstance(schedule, str):
        schedule_path = Path(schedule)
        if schedule_path.is_file():
            values = np.genfromtxt(
                schedule_path,
                delimiter=",",
                dtype=np.float32,
            )
        else:
            honeybee_schedule = schedule_by_identifier(schedule)
            if honeybee_schedule is None:
                raise ValueError(
                    f"Schedule identifier was not found: {schedule}"
                )
            values = (
                honeybee_schedule.values()
                if isinstance(honeybee_schedule, ScheduleRuleset)
                else honeybee_schedule.values
            )
    elif isinstance(schedule, PathLike):
        values = np.genfromtxt(
            Path(schedule),
            delimiter=",",
            dtype=np.float32,
        )
    elif isinstance(schedule, ScheduleRuleset):
        values = schedule.values()
    elif isinstance(schedule, ScheduleFixedInterval):
        values = schedule.values
    elif isinstance(schedule, HourlyContinuousCollection):
        values = np.asarray(
            schedule.values,
            dtype=np.float32,
        )
    else:
        values = np.asarray(
            schedule,
            dtype=np.float32,
        )

    values = np.ravel(cast("NDArray[np.float32]", values))
    # Text in a CSV file, such as a header, is read as NaN.
    # CSV 文件里的文字 (例如表头) 会读成 NaN.
    values = values[~np.isnan(values)]
    if values.shape[0] != 8760:
        raise ValueError(
            f"Schedule must contain 8760 numeric values. Got {values.shape[0]}."
        )
    return cast(
        "NDArray[np.float32]",
        values,
    )


def sun_up_mask(
    schedule_values: "NDArray[np.float32]",
    sun_up_hours: "NDArray[np.int64]",
) -> "NDArray[np.bool_]":
    """Return occupied sun-up columns for an annual daylight result matrix.

    找出全年采光矩阵里属于使用时间的列.

    Args:
        schedule_values: Schedule values for all 8760 hours.
            全年 8760 小时的时间表数值.
        sun_up_hours: Sun-up hour indices represented by result columns.
            结果的每一列对应全年第几小时.

    Returns:
        Boolean mask aligned to annual daylight matrix columns.
        和矩阵的列一一对应的布尔数组.
    """
    if schedule_values.shape[0] != 8760:
        raise ValueError(
            f"Schedule must contain 8760 values. Got {schedule_values.shape[0]}."
        )
    return cast(
        "NDArray[np.bool_]",
        schedule_values[sun_up_hours] >= _OCCUPIED,
    )


def sun_down_hours(
    schedule_values: "NDArray[np.float32]",
    sun_up_hours: "NDArray[np.int64]",
) -> int:
    """Return occupied hours not represented in sun-up result matrices.

    计算矩阵里没有对应列的使用小时数.

    Args:
        schedule_values: Schedule values for all 8760 hours.
            全年 8760 小时的时间表数值.
        sun_up_hours: Sun-up hour indices represented by result columns.
            结果的每一列对应全年第几小时.

    Returns:
        Number of occupied hours outside the sun-up hours.
        没有阳光的使用小时数.
    """
    total_occupied = int(np.count_nonzero(schedule_values >= _OCCUPIED))
    sun_up_occupied = int(
        np.count_nonzero(
            sun_up_mask(
                schedule_values,
                sun_up_hours,
            )
        )
    )
    return total_occupied - sun_up_occupied


def filter_schedule(
    daylight_ill: "NDArray[np.float32]",
    occupied_sun_up_mask: "NDArray[np.bool_]",
) -> "NDArray[np.float32]":
    """Filter an annual daylight matrix to occupied sun-up columns.

    只保留全年采光矩阵里属于使用时间的列.

    Args:
        daylight_ill: Illuminance matrix ordered as sensors by sun-up hours.
            照度矩阵, 行为传感器, 列为有阳光的小时.
        occupied_sun_up_mask: Boolean mask aligned to matrix columns.
            和矩阵的列一一对应的布尔数组.

    Returns:
        Illuminance matrix containing only occupied sun-up columns.
        只包含使用时间的照度矩阵.
    """
    if daylight_ill.ndim != 2:
        raise ValueError(
            f"Illuminance matrix must be 2D. Got {daylight_ill.shape}."
        )
    if daylight_ill.shape[1] != occupied_sun_up_mask.shape[0]:
        raise ValueError(
            "Illuminance column count must match sun-up schedule mask length. "
            f"Got {daylight_ill.shape[1]} and {occupied_sun_up_mask.shape[0]}."
        )
    return cast(
        "NDArray[np.float32]",
        daylight_ill[:, occupied_sun_up_mask],
    )
