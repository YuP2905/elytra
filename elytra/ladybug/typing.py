"""Types of the Ladybug part.

Ladybug 部分的类型.
"""

from __future__ import annotations
from pathlib import Path
from typing import (
    Literal,
    Optional,
    Tuple,
    Union,
    TYPE_CHECKING,
)
if TYPE_CHECKING:
    from ladybug.datacollection import (
        BaseCollection,
        DailyCollection,
        HourlyContinuousCollection,
        HourlyDiscontinuousCollection,
        MonthlyCollection,
        MonthlyPerHourCollection,
    )
    from ladybug.dt import DateTime
    from ladybug_geometry.geometry2d.pointvector import Point2D, Vector2D
    from ladybug_geometry.geometry3d.pointvector import Point3D, Vector3D

# Value in the metadata of a header.
# header 的元数据里的值.
type HeaderMetadataValue = Optional[Union[str, float, int, bool]]

type LadybugDataCollection = Union[
    "DailyCollection",
    "HourlyContinuousCollection",
    "HourlyDiscontinuousCollection",
    "MonthlyCollection",
    "MonthlyPerHourCollection",
]

type HourlyDataCollection = Union[
    "HourlyContinuousCollection",
    "HourlyDiscontinuousCollection",
]

# EPW, STAT, and DDY file.
# EPW, STAT 和 DDY 文件.
type WeatherFilePaths = Tuple[
    Path,
    Optional[Path],
    Optional[Path],
]

type NumericDataValue = Union["BaseCollection", float, int]

# 0: city, 1: suburban, 2: country, 3: water.
# 0: 城市, 1: 郊区, 2: 乡村, 3: 水面.
type WindTerrain = Union[
    Literal["city", "suburban", "country", "water"],
    Literal[0, 1, 2, 3],
]

type LadybugPointVector = Union[
    "Point2D",
    "Vector2D",
    "Point3D",
    "Vector3D",
]

# Time of a value: a DateTime, or the number of an hour, day, or month.
# 数值对应的时间: DateTime, 或者小时, 日, 月的序号.
type DataDateTimeValue = Union["DateTime", float, int]
