"""Sun path and positions of the sun.

太阳轨迹和太阳位置.
"""

from __future__ import annotations
from typing import (
    List,
    Optional,
    Tuple,
    Union,
    cast,
    TYPE_CHECKING,
)
from collections.abc import Sequence

from ladybug.sunpath import Sunpath
import numpy as np

if TYPE_CHECKING:
    from ladybug.analysisperiod import AnalysisPeriod
    from ladybug.dt import DateTime
    from ladybug.location import Location
    from ladybug.sunpath import Sun
    from ladybug_geometry.geometry3d.arc import Arc3D
    from ladybug_geometry.geometry3d.pointvector import Point3D, Vector3D
    from ladybug_geometry.geometry3d.polyline import Polyline3D
    from numpy.typing import NDArray


def create_sunpath(
    location: "Location",
    north: float = 0.0,
    dl_saving: Optional["AnalysisPeriod"] = None,
) -> Sunpath:
    """Create a Ladybug Sunpath from a Ladybug location.

    由 Ladybug 的 Location 创建太阳轨迹.

    Args:
        location: Ladybug location.
            Ladybug 的 Location.
        north: North angle in degrees, counterclockwise from the Y-axis.
            北向角, 单位为度, 从 Y 轴逆时针计算.
        dl_saving: Optional daylight saving analysis period.
            可选的夏令时时段.

    Returns:
        Ladybug Sunpath object.
        Ladybug 的 Sunpath 对象.
    """
    return Sunpath.from_location(
        location,
        # don't use cast!
        # 不要使用 cast!
        north,  # pyright: ignore[reportArgumentType]
        dl_saving,
    )


def get_suns(
    sunpath: Sunpath,
    hoys: Sequence[Union[float, int]],
    solar_time: bool = False,
) -> Tuple["Sun", ...]:
    """Calculate daytime suns for hours of year.

    计算全年指定小时的太阳, 只保留白天的.

    Args:
        sunpath: Ladybug Sunpath object.
            Ladybug 的 Sunpath 对象.
        hoys: Hours of year.
            全年第几小时 (HOY).
        solar_time: Whether to use solar time.
            是否使用太阳时.

    Returns:
        Sun objects that are above the horizon.
        位于地平线以上的太阳对象.
    """
    suns: List["Sun"] = []
    for hoy in hoys:
        sun = sunpath.calculate_sun_from_hoy(
            hoy,
            solar_time,
        )
        if sun.is_during_day:
            suns.append(sun)

    return tuple(suns)


def get_sun_vectors(
    suns: Sequence["Sun"],
) -> Tuple["Vector3D", ...]:
    """Return Ladybug sun vectors from suns.

    返回太阳对象的 Ladybug 太阳向量.

    Args:
        suns: Sun objects.
            太阳对象.

    Returns:
        Sun direction vectors.
        太阳光线的方向向量.
    """
    return tuple(
        sun.sun_vector
        for sun in suns
    )


def get_sun_datetimes(
    suns: Sequence["Sun"],
) -> Tuple["DateTime", ...]:
    """Return Ladybug datetimes from suns.

    返回太阳对象的 Ladybug 日期时间.

    Args:
        suns: Sun objects.
            太阳对象.

    Returns:
        Ladybug DateTime values from the sun objects.
        太阳对象的 Ladybug DateTime.
    """
    return tuple(
        cast("DateTime", sun.datetime)
        for sun in suns
    )


def get_sunpath_polylines(
    sunpath: Sunpath,
    steps_per_month: int = 10,
    solar_time: bool = False,
) -> Tuple["Polyline3D", ...]:
    """Return hourly analemma polylines for a sunpath.

    返回太阳轨迹里每个小时的 8 字线 (analemma).

    Args:
        sunpath: Ladybug Sunpath object.
            Ladybug 的 Sunpath 对象.
        steps_per_month: Number of interpolation steps per month.
            每月的插值步数.
        solar_time: Whether to use solar time.
            是否使用太阳时.

    Returns:
        Hourly analemma polylines.
        每个小时的 8 字线.
    """
    if steps_per_month < 1 or steps_per_month > 28:
        raise ValueError(
            "The steps_per_month must be between 1 and 28."
        )

    return tuple(
        cast("Polyline3D", polyline)
        for polyline in sunpath.hourly_analemma_polyline3d(
            is_solar_time=solar_time,
            steps_per_month=steps_per_month,
        )
    )


def get_sunpath_arcs(
    sunpath: Sunpath,
    daily: bool = False,
    datetimes: Optional[Sequence["DateTime"]] = None,
) -> Tuple["Arc3D", ...]:
    """Return monthly or selected daily sunpath arcs.

    返回每月或指定日期的太阳轨迹弧线.

    Args:
        sunpath: Ladybug Sunpath object.
            Ladybug 的 Sunpath 对象.
        daily: Whether to return arcs only for dates in ``datetimes``.
            是否只返回 ``datetimes`` 里的日期的弧线.
        datetimes: DateTime values used when ``daily`` is true.
            ``daily`` 为 true 时使用的 DateTime.

    Returns:
        Sunpath day arcs.
        每天的太阳轨迹弧线.
    """
    if daily and datetimes is None:
        raise ValueError(
            "If daily is True, datetimes must be provided."
        )

    if daily and datetimes is not None:
        dates = sorted(
            {
                (dt.month, dt.day)
                for dt in datetimes
            }
        )
        return tuple(
            cast(
                "Arc3D",
                sunpath.day_arc3d(
                    month,
                    day,
                ),
            )
            for month, day in dates
        )

    return tuple(
        cast(
            "Arc3D",
            arc,
        )
        for arc in sunpath.monthly_day_arc3d()
    )


def get_sun_points(
    suns: Sequence["Sun"],
) -> Tuple["Point3D", ...]:
    """Return 3D positions for suns.

    返回太阳的 3D 位置.

    Args:
        suns: Sun objects.
            太阳对象.

    Returns:
        Sun position points.
        太阳位置的点.
    """
    return tuple(
        sun.position_3d()
        for sun in suns
    )


def get_sun_altitudes_azimuths(
    suns: Sequence["Sun"],
) -> "NDArray[np.float64]":
    """Return sun altitude and azimuth values.

    返回太阳的高度角和方位角.

    Args:
        suns: Sun objects.
            太阳对象.

    Returns:
        Float64 array with shape ``(2, n)`` ordered as altitude and azimuth.
        形状为 ``(2, n)`` 的 float64 数组, 依次为高度角和方位角.
    """
    altitude_azimuth: List[Tuple[float, float]] = []
    for sun in suns:
        altitude_azimuth.append(
            (
                sun.altitude,
                sun.azimuth,
            )
        )

    return np.asarray(
        altitude_azimuth,
        dtype=np.float64,
    ).T
