"""Daylight metrics: DA, cDA, UDI, sDA, ASE, and uniformity.

采光指标: DA, cDA, UDI, sDA, ASE 和照度均匀度.
"""

from __future__ import annotations

from contextlib import redirect_stderr
from io import StringIO
from typing import (
    Dict,
    Optional,
    TYPE_CHECKING,
    cast,
)
import logging

import numpy as np

from ...logger import logger
from .._warning import RADIANCE_RULES, message_level
from .typing import DaylightMetrics

with redirect_stderr(StringIO()) as _printed:
    from honeybee_radiance_postprocess import IS_GPU as POSTPROCESS_IS_GPU
    from honeybee_radiance_postprocess import np as postprocess_np
    from honeybee_radiance_postprocess.metrics import (
        ase_array2d,
        cda_array2d,
        da_array2d,
        udi_array2d,
        udi_lower_array2d,
        udi_upper_array2d,
    )

# A program sets the level of its log only after the imports, so a detail would
# always appear here.
# 程序在导入之后才设置日志级别, 所以 DEBUG 内容在这里总会显示, 因此只输出警告.
if message_level(RADIANCE_RULES, _printed.getvalue()) >= logging.WARNING:
    logger.warning(_printed.getvalue())

if TYPE_CHECKING:
    from pathlib import Path
    from numpy.typing import NDArray

    from .typing import (
        AnnualGroupResult,
        AnnualResult,
        AnnualMetrics,
        GridMetrics,
        ScheduleInput,
    )


from .schedule import (
    schedule_array,
    filter_schedule,
    sun_down_hours,
    sun_up_mask,
)
from .utils import (
    load_npy,
    load_sun_up_hours,
)


# honeybee-radiance-postprocess returns percent, and calculates on the GPU if CuPy
# works. These functions return fractions from 0 to 1 as NumPy arrays.
# honeybee-radiance-postprocess 返回百分比, CuPy 可用时在 GPU 上计算.
# 这里的函数返回 0 到 1 的比例, 类型为 NumPy 数组.
def da_map(
    daylight_ill: "NDArray[np.float32]",
    threshold: float = 300.0,
    *,
    occupied_hours: Optional[int] = None,
) -> "NDArray[np.float32]":
    """Calculate daylight autonomy fraction for each sensor.

    计算每个传感器的 DA: 照度达到阈值的使用时间占比.

    Args:
        daylight_ill: Illuminance matrix ordered as sensors by timesteps.
            照度矩阵, 行为传感器, 列为时间步.
        threshold: Illuminance threshold in lux.
            照度阈值, 单位 lux.
        occupied_hours: Number of occupied hours used as denominator.
            作为分母的使用小时数.

    Returns:
        DA fraction values for each sensor.
        每个传感器的 DA, 范围 0 到 1.
    """
    if occupied_hours is None:
        occupied_hours = daylight_ill.shape[1]
    if occupied_hours <= 0:
        raise ValueError("occupied_hours must be greater than 0.")

    result = da_array2d(
        cast("NDArray[np.float32]", postprocess_np.asarray(daylight_ill)),
        total_occ=occupied_hours,
        threshold=threshold,
    )
    if POSTPROCESS_IS_GPU:
        result = postprocess_np.asnumpy(cast("NDArray[np.float32]", result))

    return cast(
        "NDArray[np.float32]",
        np.asarray(
            result / 100.0,
            dtype=np.float32,
        ),
    )


def cda_map(
    daylight_ill: "NDArray[np.float32]",
    threshold: float = 300.0,
    *,
    occupied_hours: Optional[int] = None,
) -> "NDArray[np.float32]":
    """Calculate continuous daylight autonomy fraction for each sensor.

    计算每个传感器的 cDA: 和 DA 相同, 但照度低于阈值的时间按比例计入.

    Args:
        daylight_ill: Illuminance matrix ordered as sensors by timesteps.
            照度矩阵, 行为传感器, 列为时间步.
        threshold: Illuminance threshold in lux.
            照度阈值, 单位 lux.
        occupied_hours: Number of occupied hours used as denominator.
            作为分母的使用小时数.

    Returns:
        Continuous DA fraction values for each sensor.
        每个传感器的 cDA, 范围 0 到 1.
    """
    if occupied_hours is None:
        occupied_hours = daylight_ill.shape[1]
    if occupied_hours <= 0:
        raise ValueError("occupied_hours must be greater than 0.")

    result = cda_array2d(
        cast("NDArray[np.float32]", postprocess_np.asarray(daylight_ill)),
        total_occ=occupied_hours,
        threshold=threshold,
    )
    if POSTPROCESS_IS_GPU:
        result = postprocess_np.asnumpy(cast("NDArray[np.float32]", result))

    return cast(
        "NDArray[np.float32]",
        np.asarray(
            result / 100.0,
            dtype=np.float32,
        ),
    )


def udi_map(
    daylight_ill: "NDArray[np.float32]",
    lower_threshold: float = 100.0,
    upper_threshold: float = 3000.0,
    *,
    occupied_hours: Optional[int] = None,
) -> "NDArray[np.float32]":
    """Calculate useful daylight illuminance fraction for each sensor.

    计算每个传感器的 UDI: 照度在上下限之间的使用时间占比.

    Args:
        daylight_ill: Illuminance matrix ordered as sensors by timesteps.
            照度矩阵, 行为传感器, 列为时间步.
        lower_threshold: Lower useful illuminance threshold in lux.
            UDI 的照度下限, 单位 lux.
        upper_threshold: Upper useful illuminance threshold in lux.
            UDI 的照度上限, 单位 lux.
        occupied_hours: Number of occupied hours used as denominator.
            作为分母的使用小时数.

    Returns:
        UDI fraction values for each sensor.
        每个传感器的 UDI, 范围 0 到 1.
    """
    if occupied_hours is None:
        occupied_hours = daylight_ill.shape[1]
    if occupied_hours <= 0:
        raise ValueError("occupied_hours must be greater than 0.")

    result = udi_array2d(
        cast("NDArray[np.float32]", postprocess_np.asarray(daylight_ill)),
        total_occ=occupied_hours,
        min_t=lower_threshold,
        max_t=upper_threshold,
    )
    if POSTPROCESS_IS_GPU:
        result = postprocess_np.asnumpy(cast("NDArray[np.float32]", result))

    return cast(
        "NDArray[np.float32]",
        np.asarray(
            result / 100.0,
            dtype=np.float32,
        ),
    )


def udi_low_map(
    daylight_ill: "NDArray[np.float32]",
    lower_threshold: float = 100.0,
    *,
    occupied_hours: Optional[int] = None,
    sun_down_hours: int = 0,
) -> "NDArray[np.float32]":
    """Calculate lower-than-UDI fraction for each sensor.

    计算每个传感器照度低于 UDI 下限的使用时间占比.

    Args:
        daylight_ill: Illuminance matrix ordered as sensors by timesteps.
            照度矩阵, 行为传感器, 列为时间步.
        lower_threshold: Lower useful illuminance threshold in lux.
            UDI 的照度下限, 单位 lux.
        occupied_hours: Number of occupied hours used as denominator.
            作为分母的使用小时数.
        sun_down_hours: Occupied hours without sun-up result columns.
            矩阵里没有对应列的使用小时数, 即没有阳光的时间.

    Returns:
        Lower-than-UDI fraction values for each sensor.
        每个传感器低于 UDI 下限的占比, 范围 0 到 1.
    """
    if occupied_hours is None:
        occupied_hours = daylight_ill.shape[1] + sun_down_hours
    if occupied_hours <= 0:
        raise ValueError("occupied_hours must be greater than 0.")

    result = udi_lower_array2d(
        cast("NDArray[np.float32]", postprocess_np.asarray(daylight_ill)),
        total_occ=occupied_hours,
        min_t=lower_threshold,
        sun_down_occ_hours=sun_down_hours,
    )
    if POSTPROCESS_IS_GPU:
        result = postprocess_np.asnumpy(cast("NDArray[np.float32]", result))

    return cast(
        "NDArray[np.float32]",
        np.asarray(
            result / 100.0,
            dtype=np.float32,
        ),
    )


def udi_up_map(
    daylight_ill: "NDArray[np.float32]",
    upper_threshold: float = 3000.0,
    *,
    occupied_hours: Optional[int] = None,
) -> "NDArray[np.float32]":
    """Calculate higher-than-UDI fraction for each sensor.

    计算每个传感器照度高于 UDI 上限的使用时间占比.

    Args:
        daylight_ill: Illuminance matrix ordered as sensors by timesteps.
            照度矩阵, 行为传感器, 列为时间步.
        upper_threshold: Upper useful illuminance threshold in lux.
            UDI 的照度上限, 单位 lux.
        occupied_hours: Number of occupied hours used as denominator.
            作为分母的使用小时数.

    Returns:
        Higher-than-UDI fraction values for each sensor.
        每个传感器高于 UDI 上限的占比, 范围 0 到 1.
    """
    if occupied_hours is None:
        occupied_hours = daylight_ill.shape[1]
    if occupied_hours <= 0:
        raise ValueError("occupied_hours must be greater than 0.")

    result = udi_upper_array2d(
        cast("NDArray[np.float32]", postprocess_np.asarray(daylight_ill)),
        total_occ=occupied_hours,
        max_t=upper_threshold,
    )
    if POSTPROCESS_IS_GPU:
        result = postprocess_np.asnumpy(cast("NDArray[np.float32]", result))

    return cast(
        "NDArray[np.float32]",
        np.asarray(
            result / 100.0,
            dtype=np.float32,
        ),
    )


def sda(
    DA_map: "NDArray[np.float32]",
    threshold: float = 0.5,
) -> float:
    """Calculate spatial daylight autonomy from a DA map.

    由 DA 计算 sDA: DA 达标的传感器占比.

    Args:
        DA_map: Daylight autonomy fraction values for each sensor.
            每个传感器的 DA, 范围 0 到 1.
        threshold: Minimum DA fraction for a passing sensor.
            传感器达标所需的最小 DA.

    Returns:
        Fraction of sensors passing the DA target.
        DA 达标的传感器占比.
    """
    return float(np.mean(DA_map >= threshold))


def ase_map(
    direct_ill: "NDArray[np.float32]",
    threshold: float = 1000.0,
) -> "NDArray[np.float32]":
    """Calculate annual sunlight exposure hours for each sensor.

    计算每个传感器直射照度超过阈值的小时数, 用于 ASE.

    Args:
        direct_ill: Direct illuminance matrix ordered as sensors by timesteps.
            直射照度矩阵, 行为传感器, 列为时间步.
        threshold: Direct illuminance threshold in lux.
            直射照度阈值, 单位 lux.

    Returns:
        Direct-sun hours above threshold for each sensor.
        每个传感器直射照度超过阈值的小时数.
    """
    _, result = ase_array2d(
        cast("NDArray[np.float32]", postprocess_np.asarray(direct_ill)),
        direct_threshold=threshold,
    )
    if POSTPROCESS_IS_GPU:
        result = postprocess_np.asnumpy(cast("NDArray[np.float32]", result))

    return cast(
        "NDArray[np.float32]",
        np.asarray(
            result,
            dtype=np.float32,
        ),
    )


def ase(
    ASE_map: "NDArray[np.float32]",
    threshold: float = 250.0,
) -> float:
    """Calculate annual sunlight exposure fraction.

    计算 ASE: 直射光小时数过多的传感器占比.

    Args:
        ASE_map: Direct-sun hours for each sensor.
            每个传感器的直射光小时数.
        threshold: Direct-sun hours from which a sensor counts.
            传感器的直射光小时数达到这个值就计入.

    Returns:
        Fraction of sensors that reach the direct-sun hour threshold.
        直射光小时数达到阈值的传感器占比.
    """
    return float(np.mean(ASE_map >= threshold))


def uniformity_map(
    daylight_ill: "NDArray[np.float32]",
) -> "NDArray[np.float32]":
    """Calculate min-to-mean illuminance ratio for each timestep.

    计算每个时间步的照度均匀度: 最小值除以平均值.

    Args:
        daylight_ill: Illuminance matrix ordered as sensors by timesteps.
            照度矩阵, 行为传感器, 列为时间步.

    Returns:
        Uniformity ratio for each timestep.
        每个时间步的照度均匀度.
    """
    min_ill = cast("NDArray[np.float32]", daylight_ill.min(axis=0))
    mean_ill = cast("NDArray[np.float32]", daylight_ill.mean(axis=0))

    return cast(
        "NDArray[np.float32]",
        np.divide(
            min_ill,
            mean_ill,
            out=np.zeros_like(min_ill),
            where=mean_ill > 0.0,
        ),
    )


def uniformity(
    uniformity_map: "NDArray[np.float32]",
) -> float:
    """Calculate average illuminance uniformity.

    计算平均照度均匀度.

    Args:
        uniformity_map: Uniformity ratio for each timestep.
            每个时间步的照度均匀度.

    Returns:
        Average uniformity ratio.
        平均照度均匀度.
    """
    return float(np.mean(uniformity_map))


def daylight_metrics(
    total_ill: "NDArray[np.float32]",
    direct_ill: Optional["NDArray[np.float32]"],
    sun_up_hours: "NDArray[np.int64]",
    schedule: "ScheduleInput",
    *,
    da_threshold: float = 300.0,
    udi_lower_threshold: float = 100.0,
    udi_upper_threshold: float = 3000.0,
    ase_threshold: float = 1000.0,
    ase_hours: float = 250.0,
    sda_threshold: float = 0.5,
) -> DaylightMetrics:
    """Calculate annual daylight metrics from result matrices and a schedule.

    由照度矩阵和时间表计算全年采光指标.

    Args:
        total_ill: Total illuminance matrix ordered as sensors by sun-up hours.
            总照度矩阵, 行为传感器, 列为有阳光的小时.
        direct_ill: Direct illuminance matrix ordered as sensors by sun-up hours.
            If it is ``None``, the ASE values are NaN.
            直射照度矩阵, 行为传感器, 列为有阳光的小时. 为 ``None`` 时 ASE 的值是 NaN.
        sun_up_hours: Sun-up hour indices represented by matrix columns.
            矩阵的每一列对应全年第几小时.
        schedule: Occupancy schedule input.
            使用时间表.
        da_threshold: DA and cDA illuminance threshold in lux.
            DA 和 cDA 的照度阈值, 单位 lux.
        udi_lower_threshold: Lower UDI illuminance threshold in lux.
            UDI 的照度下限, 单位 lux.
        udi_upper_threshold: Upper UDI illuminance threshold in lux.
            UDI 的照度上限, 单位 lux.
        ase_threshold: ASE direct illuminance threshold in lux.
            ASE 的直射照度阈值, 单位 lux.
        ase_hours: ASE hour threshold.
            ASE 的小时数阈值.
        sda_threshold: sDA sensor pass threshold.
            sDA 中传感器达标所需的最小 DA.

    Returns:
        Daylight metric values for one sensor grid.
        一个传感器网格的采光指标.
    """
    if direct_ill is not None and total_ill.shape != direct_ill.shape:
        raise ValueError(
            "Total and direct illuminance matrices must have the same shape. "
            f"Got {total_ill.shape} and {direct_ill.shape}."
        )
    if total_ill.ndim != 2:
        raise ValueError(
            f"Illuminance matrices must be 2D. Got {total_ill.shape}."
        )
    if total_ill.shape[1] != sun_up_hours.shape[0]:
        raise ValueError(
            "Illuminance column count must match sun-up hour count. "
            f"Got {total_ill.shape[1]} and {sun_up_hours.shape[0]}."
        )

    schedule_values = schedule_array(schedule)
    occupied_mask = sun_up_mask(
        schedule_values,
        sun_up_hours,
    )
    # The matrices only contain the hours with sun, but occupied hours without sun also
    # count in the denominator.
    # 矩阵只包含有阳光的小时, 但没有阳光的使用时间也要计入分母.
    occupied_hours = int(np.count_nonzero(schedule_values >= 0.1))
    sun_down_hour_count = sun_down_hours(
        schedule_values,
        sun_up_hours,
    )

    occupied_total_ill = filter_schedule(
        total_ill,
        occupied_mask,
    )

    da_values = da_map(
        occupied_total_ill,
        da_threshold,
        occupied_hours=occupied_hours,
    )
    cda_values = cda_map(
        occupied_total_ill,
        da_threshold,
        occupied_hours=occupied_hours,
    )
    udi_values = udi_map(
        occupied_total_ill,
        udi_lower_threshold,
        udi_upper_threshold,
        occupied_hours=occupied_hours,
    )
    udi_lower_values = udi_low_map(
        occupied_total_ill,
        udi_lower_threshold,
        occupied_hours=occupied_hours,
        sun_down_hours=sun_down_hour_count,
    )
    udi_upper_values = udi_up_map(
        occupied_total_ill,
        udi_upper_threshold,
        occupied_hours=occupied_hours,
    )
    ase_values = ase_map(
        filter_schedule(
            direct_ill,
            occupied_mask,
        ),
        ase_threshold,
    ) if direct_ill is not None else None

    return {
        "da": da_values.tolist(),
        "cda": cda_values.tolist(),
        "udi": udi_values.tolist(),
        "udi_lower": udi_lower_values.tolist(),
        "udi_upper": udi_upper_values.tolist(),
        "ase_hours": (
            ase_values.tolist()
            if ase_values is not None
            else [float("nan")] * len(total_ill)
        ),
        "sda": sda(
            da_values,
            sda_threshold,
        ),
        "ase": ase(
            ase_values,
            ase_hours,
        ) if ase_values is not None else float("nan"),
    }


def metrics_for_group(
    aperture_group: "AnnualGroupResult",
    sun_up_hours: "NDArray[np.int64]",
    schedule: "ScheduleInput",
    *,
    da_threshold: float = 300.0,
    udi_lower_threshold: float = 100.0,
    udi_upper_threshold: float = 3000.0,
    ase_threshold: float = 1000.0,
    ase_hours: float = 250.0,
    sda_threshold: float = 0.5,
) -> "GridMetrics":
    """Calculate metrics for every sensor grid in one aperture group.

    计算一个窗组里所有传感器网格的采光指标.

    Args:
        aperture_group: Annual daylight aperture group result metadata.
            全年采光模拟中一个窗组的结果文件.
        sun_up_hours: Sun-up hour indices represented by matrix columns.
            矩阵的每一列对应全年第几小时.
        schedule: Occupancy schedule input.
            使用时间表.
        da_threshold: DA and cDA illuminance threshold in lux.
            DA 和 cDA 的照度阈值, 单位 lux.
        udi_lower_threshold: Lower UDI illuminance threshold in lux.
            UDI 的照度下限, 单位 lux.
        udi_upper_threshold: Upper UDI illuminance threshold in lux.
            UDI 的照度上限, 单位 lux.
        ase_threshold: ASE direct illuminance threshold in lux.
            ASE 的直射照度阈值, 单位 lux.
        ase_hours: ASE hour threshold.
            ASE 的小时数阈值.
        sda_threshold: sDA sensor pass threshold.
            sDA 中传感器达标所需的最小 DA.

    Returns:
        Sensor grid identifiers mapped to daylight metric values.
        以传感器网格标识为键, 值为采光指标.
    """
    total_files: Dict[str, "Path"] = {
        npy_file.stem: npy_file
        for npy_file in aperture_group["total_npy"]
    }
    direct_files: Dict[str, "Path"] = {
        npy_file.stem: npy_file
        for npy_file in aperture_group["direct_npy"]
    }
    missing_total = sorted(set(direct_files) - set(total_files))
    # Only the enhanced recipe writes direct files.
    # 只有 enhanced recipe 会写直射照度文件.
    missing_direct = sorted(
        set(total_files) - set(direct_files)
    ) if len(direct_files) > 0 else []
    if len(missing_total) > 0 or len(missing_direct) > 0:
        raise ValueError(
            "Total and direct npy files must have matching grid names. "
            f"Missing total: {missing_total}. Missing direct: {missing_direct}."
        )

    return {
        grid_name: daylight_metrics(
            load_npy(total_files[grid_name]),
            load_npy(direct_files[grid_name]) if len(direct_files) > 0 else None,
            sun_up_hours,
            schedule,
            da_threshold=da_threshold,
            udi_lower_threshold=udi_lower_threshold,
            udi_upper_threshold=udi_upper_threshold,
            ase_threshold=ase_threshold,
            ase_hours=ase_hours,
            sda_threshold=sda_threshold,
        )
        for grid_name in sorted(total_files)
    }


def annual_metrics(
    result: "AnnualResult",
    schedule: "ScheduleInput",
    *,
    sun_up_hours: Optional["NDArray[np.int64]"] = None,
    da_threshold: float = 300.0,
    udi_lower_threshold: float = 100.0,
    udi_upper_threshold: float = 3000.0,
    ase_threshold: float = 1000.0,
    ase_hours: float = 250.0,
    sda_threshold: float = 0.5,
) -> "AnnualMetrics":
    """Calculate metrics for every aperture group and sensor grid.

    计算所有窗组和传感器网格的采光指标.

    Args:
        result: Return value from ``run_annual``.
            ``run_annual`` 的返回值.
        schedule: Occupancy schedule input.
            使用时间表.
        sun_up_hours: Optional sun-up hour indices. If omitted, they are read
            from the recipe results folder.
            可选, 有阳光的小时在全年的序号. 默认从 recipe 的结果文件夹读取.
        da_threshold: DA and cDA illuminance threshold in lux.
            DA 和 cDA 的照度阈值, 单位 lux.
        udi_lower_threshold: Lower UDI illuminance threshold in lux.
            UDI 的照度下限, 单位 lux.
        udi_upper_threshold: Upper UDI illuminance threshold in lux.
            UDI 的照度上限, 单位 lux.
        ase_threshold: ASE direct illuminance threshold in lux.
            ASE 的直射照度阈值, 单位 lux.
        ase_hours: ASE hour threshold.
            ASE 的小时数阈值.
        sda_threshold: sDA sensor pass threshold.
            sDA 中传感器达标所需的最小 DA.

    Returns:
        Aperture groups mapped to sensor grid daylight metric values.
        以窗组为键, 值为各传感器网格的采光指标.
    """
    if sun_up_hours is None:
        sun_up_hours = load_sun_up_hours(result["results"] / "sun-up-hours.txt")

    return {
        group_name: metrics_for_group(
            aperture_group,
            sun_up_hours,
            schedule,
            da_threshold=da_threshold,
            udi_lower_threshold=udi_lower_threshold,
            udi_upper_threshold=udi_upper_threshold,
            ase_threshold=ase_threshold,
            ase_hours=ase_hours,
            sda_threshold=sda_threshold,
        )
        for group_name, aperture_group in result["aperture_groups"].items()
    }
