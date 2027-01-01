"""Analysis periods and hours of the year.

分析时段和全年小时数 (HOY).
"""

from __future__ import annotations
from typing import (
    Tuple,
    TYPE_CHECKING,
)
if TYPE_CHECKING:
    from ladybug.dt import datetime

from ladybug.dt import DateTime
from ladybug.analysisperiod import AnalysisPeriod


def construct_analysis_period(
    start_month: int = 1,
    start_day: int = 1,
    start_hour: int = 0,
    end_month: int = 12,
    end_day: int = 31,
    end_hour: int = 23,
    timestep: int = 1,
) -> Tuple[AnalysisPeriod, Tuple[int, ...], Tuple["datetime", ...]]:
    """Create an analysis period for a slice of time during the year.

    创建一年中某段时间的分析时段.

    Args:
        start_month: Start month.
            开始月.
        start_day: Start day.
            开始日.
        start_hour: Start hour.
            开始小时.
        end_month: End month.
            结束月.
        end_day: End day.
            结束日.
        end_hour: End hour.
            结束小时.
        timestep: Number of timesteps per hour.
            每小时的时间步数.

    Returns:
        A tuple containing the analysis period, HOYs, and datetimes.
        分析时段, 以及其中的 HOY 和日期时间.
    """
    period = AnalysisPeriod(
        start_month,
        start_day,
        start_hour,
        end_month,
        end_day,
        end_hour,
        timestep,
    )

    return (
        period,
        period.hoys,
        period.datetimes,
    )

def calculate_hoy(
    month: int = 9,
    day: int = 21,
    hour: int = 12,
    minute: int = 0,
) -> Tuple[float, int, DateTime]:
    """Calculate HOY, DOY, and DateTime from a date and time.

    由日期和时间计算 HOY (全年第几小时), DOY (全年第几天) 和 DateTime.

    Args:
        month: Month of year.
            月.
        day: Day of month.
            日.
        hour: Hour of day.
            小时.
        minute: Minute of hour.
            分钟.

    Returns:
        A tuple containing HOY, DOY, and Ladybug DateTime.
        HOY, DOY 和 Ladybug DateTime.
    """
    date = DateTime(
        month,
        day,
        hour,
        minute,
    )

    return (
        date.hoy,
        date.doy,
        date,
    )
