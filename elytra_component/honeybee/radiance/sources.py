"""Weather data and skies for the recipes.

recipe 使用的天气数据和天空.
"""

from __future__ import annotations
from typing import (
    Optional,
    Sequence,
    TYPE_CHECKING,
    Union,
)
if TYPE_CHECKING:
    from os import PathLike
    from ladybug.location import Location

from honeybee_radiance.lightsource.sky import (
    CIE,
    ClimateBased,
    CertainIrradiance,
)
from ladybug.wea import Wea
from pathlib import Path


def wea_from_epw(
    epw_file: Union[str, "PathLike[str]"],
    hoys: Optional[Union[int, float, Sequence[int], Sequence[float]]] = None,
    timestep: int = 1,
) -> Wea:
    """Create a Ladybug WEA object from an EPW file.

    由 EPW 文件创建 Ladybug 的 Wea 对象.

    Args:
        epw_file: EPW weather file.
            EPW 天气文件.
        hoys: Optional hours of year used to filter the WEA.
            可选, 只保留全年里的这些小时.
        timestep: Number of timesteps per hour.
            每小时的时间步数.

    Returns:
        A Ladybug WEA object.
        Ladybug 的 Wea 对象.
    """
    epw = Path(epw_file)
    if not epw.exists() or epw.suffix.lower() != ".epw":
        raise FileNotFoundError(
            f"EPW file '{epw_file}' does not exist or is not a valid EPW file."
        )
    hoys = (hoys,) if isinstance(hoys, (int, float)) else hoys

    wea = Wea.from_epw_file(
        epw_file,
        timestep,
    )
    if hoys is not None and len(hoys) > 0:
        wea = wea.filter_by_hoys(hoys)

    return wea


def cie_sky(
    location: "Location",
    month: int,
    day: int,
    hour: float,
    sky_type: int = 0,
    north: float = 0.0,
) -> CIE:
    """Create a point-in-time standard Radiance CIE sky.

    创建单时刻的 CIE 标准天空.

    Args:
        location: Ladybug Location used to set the sun position.
            用于确定太阳位置的 Ladybug Location.
        month: Month of the year.
            月.
        day: Day of the month.
            日.
        hour: Hour of the day.
            小时.
        sky_type: CIE sky type. 0: sunny with sun, 1: sunny without sun, 2: intermediate
            with sun, 3: intermediate without sun, 4: cloudy, 5: uniform.
            CIE 天空类型. 0: 晴天有太阳, 1: 晴天无太阳, 2: 中间天空有太阳,
            3: 中间天空无太阳, 4: 阴天, 5: 均匀天空.
        north: North angle in degrees, counterclockwise from the Y-axis.
            北向角, 单位为度, 从 Y 轴逆时针计算.

    Returns:
        A Honeybee CIE sky for point-in-time recipes.
        用于单时刻 recipe 的 Honeybee CIE 天空.
    """
    return CIE.from_location(
        location,
        month,
        day,
        hour,
        sky_type,
        north,  # pyright: ignore[reportArgumentType]
    )


def climatebased_sky(
    wea: Wea,
    month: int,
    day: int,
    hour: float,
    north: float = 0.0,
    colored: bool = False,
) -> ClimateBased:
    """Create a point-in-time climate-based sky from a Wea.

    由 Wea 对象创建单时刻的气候天空.

    Args:
        wea: Ladybug Wea used to obtain direct and diffuse irradiance.
            提供直射和散射辐照度的 Ladybug Wea 对象.
        month: Month of the year.
            月.
        day: Day of the month.
            日.
        hour: Hour of the day.
            小时.
        north: North angle in degrees, counterclockwise from the Y-axis.
            北向角, 单位为度, 从 Y 轴逆时针计算.
        colored: Whether the sky is rendered in full color.
            天空是否使用彩色.

    Returns:
        A Honeybee climate-based sky for point-in-time recipes.
        用于单时刻 recipe 的 Honeybee 气候天空.
    """
    return ClimateBased.from_wea(
        wea,
        month,
        day,
        hour,
        north,  # pyright: ignore[reportArgumentType]
        is_colored=colored,
    )


def custom_sky(
    location: "Location",
    dir_rad: float,
    diff_rad: float,
    month: int,
    day: int,
    hour: float,
    north: float = 0.0,
    colored: bool = False,
) -> ClimateBased:
    """Create a custom sky from direct and diffuse irradiance.

    由直射和散射辐照度创建自定义天空.

    Args:
        location: Ladybug Location used to set the sun position.
            用于确定太阳位置的 Ladybug Location.
        dir_rad: Direct normal irradiance in W/m2.
            法向直射辐照度, 单位 W/m2.
        diff_rad: Diffuse horizontal irradiance in W/m2.
            水平散射辐照度, 单位 W/m2.
        month: Month of the year.
            月.
        day: Day of the month.
            日.
        hour: Hour of the day.
            小时.
        north: North angle in degrees, counterclockwise from the Y-axis.
            北向角, 单位为度, 从 Y 轴逆时针计算.
        colored: Whether the sky is rendered in full color.
            天空是否使用彩色.

    Returns:
        A Honeybee climate-based sky for point-in-time recipes.
        用于单时刻 recipe 的 Honeybee 气候天空.
    """
    return ClimateBased.from_location(
        location,
        month,
        day,
        hour,
        dir_rad,
        diff_rad,
        north,  # pyright: ignore[reportArgumentType]
        is_colored=colored,
    )


def certain_illuminance(
    value: float = 10000.0,
) -> CertainIrradiance:
    """Create a uniform sky that yields a certain illuminance.

    创建能产生指定照度的均匀天空.

    Args:
        value: Desired sky horizontal illuminance in lux.
            需要的室外水平照度, 单位 lux.

    Returns:
        A Honeybee sky for point-in-time recipes.
        用于单时刻 recipe 的 Honeybee 天空.
    """
    return CertainIrradiance.from_illuminance(
        value,  # pyright: ignore[reportArgumentType]
    )
