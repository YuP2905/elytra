"""Split, filter, and align data collections.

拆分, 筛选和对齐数据集合.
"""

from __future__ import annotations
from typing import (
    List,
    Tuple,
    Union,
    cast,
    TYPE_CHECKING,
)
from collections.abc import Mapping, Sequence

from ladybug.datacollection import (
    BaseCollection,
    MonthlyPerHourCollection,
    HourlyContinuousCollection,
    HourlyDiscontinuousCollection,
)
from ladybug.dt import DateTime
import numpy as np

if TYPE_CHECKING:
    from ladybug.analysisperiod import AnalysisPeriod
    from ladybug.header import Header
    from ladybug.sunpath import Sun
    from ladybug.datatype.base import DataTypeBase
    from numpy.typing import NDArray

    from ..typing import (
        DataDateTimeValue,
        HeaderMetadataValue,
        HourlyDataCollection,
        LadybugDataCollection,
    )



def deconstruct_data(
    data: BaseCollection,
) -> Tuple["Header", Tuple[float, ...]]:
    """Deconstruct a Ladybug data collection into header and values.

    把 Ladybug 数据集合拆成 header 和数值.

    Args:
        data: A Ladybug data collection.
            Ladybug 数据集合.

    Returns:
        A tuple containing:
        - header: The collection header.
        - values: The collection values converted to float.
        header, 以及转换成 float 的数值.
    """
    return (
        data.header,
        tuple(
            float(value)
            for value in cast(Sequence[Union[float, int]], data.values)
        ),
    )


def deconstruct_header(
    header: "Header",
) -> Tuple["DataTypeBase", str, "AnalysisPeriod", Tuple[str, ...]]:
    """Deconstruct a Ladybug header into its fields.

    把 Ladybug 的 header 拆成各个字段.

    Args:
        header: A Ladybug header.
            Ladybug 的 header.

    Returns:
        A tuple containing:
        - data_type: Ladybug data type.
        - unit: Header unit.
        - analysis_period: Header analysis period.
        - metadata: Metadata entries formatted as ``key: value``.
        数据类型, 单位, 分析时段, 以及格式为 ``key: value`` 的元数据.
    """
    metadata_values = cast("Mapping[str, HeaderMetadataValue]", header.metadata)
    metadata = tuple(
        f"{key}: {value}"
        for key, value in metadata_values.items()
    )
    return (
        header.data_type,
        header.unit,
        header.analysis_period,
        metadata,
    )


def data_datetimes(
    data: "LadybugDataCollection",
) -> Tuple["DataDateTimeValue", ...]:
    """Return the hour, day, or month values associated with collection values.

    返回数据集合里每个数值对应的时间.

    Args:
        data: Ladybug data collection.
            Ladybug 数据集合.

    Returns:
        HOY for hourly data, day of the year for daily data, or month for monthly data.
        For monthly-per-hour data, HOY on the first day of the month.
        逐时数据为 HOY, 逐日数据为全年第几天, 逐月数据为月份.
        逐月逐时数据为每月 1 日对应时刻的 HOY.
    """
    # HourlyContinuousCollection is a subclass of it.
    # HourlyContinuousCollection 是它的子类.
    if isinstance(data, HourlyDiscontinuousCollection):
        datetimes = cast(Sequence["DateTime"], data.datetimes)
        return tuple(
            dt.hoy
            for dt in datetimes
        )

    if isinstance(data, MonthlyPerHourCollection):
        # The times are not DateTime objects, but tuples of month, hour, and minute.
        # 这里的时间不是 DateTime 对象, 而是 (月, 时, 分).
        months_hours = cast(Sequence[Tuple[int, int, int]], data.datetimes)
        is_leap_year = data.header.analysis_period.is_leap_year
        return tuple(
            DateTime(
                month=month,
                day=1,
                hour=hour,
                minute=minute,
                leap_year=is_leap_year,
            ).hoy
            for month, hour, minute in months_hours
        )

    return tuple(
        cast(Sequence[int], data.datetimes)
    )


def filter_data_collection_by_statement(
    data: Union[BaseCollection, Sequence[BaseCollection]],
    statement: str,
) -> Union[BaseCollection, Tuple[BaseCollection, ...]]:
    """Filter one or more Ladybug data collections by a statement.

    按条件语句筛选一个或多个 Ladybug 数据集合.

    Args:
        data: One collection or aligned collections.
            一个数据集合, 或时间对齐的多个数据集合.
        statement: Ladybug conditional statement, such as ``a > 25``.
            Ladybug 条件语句, 例如 ``a > 25``.

    Returns:
        One filtered collection when one collection is supplied, otherwise a
        tuple of filtered collections.
        输入一个数据集合时返回一个, 否则返回 tuple.
    """
    data_collections = (data,) if isinstance(data, BaseCollection) else tuple(data)
    filtered_data = cast(
        List["BaseCollection"],
        BaseCollection.filter_collections_by_statement(
            data_collections,
            statement,
        ),
    )

    return filtered_data[0] if len(filtered_data) == 1 else tuple(filtered_data)


def align_hoys_by_hourly_data_collection(
    hoys: Union[Sequence[Union[float, int]], float, int],
    data: Union["HourlyDataCollection", Sequence["HourlyDataCollection"]],
) -> "NDArray[np.float64]":
    """Return HOYs that exist in one or more aligned hourly collections.

    返回逐时数据集合里存在的 HOY.

    Args:
        hoys: One HOY or multiple HOY values.
            一个或多个 HOY.
        data: One hourly collection or aligned hourly collections.
            一个逐时数据集合, 或时间对齐的多个逐时数据集合.

    Returns:
        Float64 array of HOY values that exist in the hourly collection data.
        逐时数据集合里存在的 HOY, float64 数组.
    """
    hoy_values = (hoys,) if isinstance(hoys, (float, int)) else tuple(hoys)
    if isinstance(
        data,
        (
            HourlyContinuousCollection,
            HourlyDiscontinuousCollection,
        ),
    ):
        data_collections: Tuple["HourlyDataCollection", ...] = (data,)
    else:
        data_collections = tuple(data)

    first_data = data_collections[0]
    if len(data_collections) > 1:
        is_aligned = all(
            first_data.is_collection_aligned(data_collection)
            for data_collection in data_collections[1:]
        )
        if not is_aligned:
            raise ValueError(
                "The data collections are not aligned."
            )

    first_data_datetimes = cast(Sequence["DateTime"], first_data.datetimes)
    data_hoys = {
        datetime.hoy
        for datetime in first_data_datetimes
    }
    aligned_hoys = tuple(
        hoy
        for hoy in hoy_values
        if hoy in data_hoys
    )

    return np.asarray(
        aligned_hoys,
        dtype=np.float64,
    )


def align_hourly_data_collection_by_suns(
    data: Union["HourlyDataCollection", Sequence["HourlyDataCollection"]],
    suns: Sequence["Sun"],
) -> Union["HourlyDataCollection", Tuple["HourlyDataCollection", ...]]:
    """Filter hourly collections to the datetimes represented by suns.

    只保留太阳对象所在时刻的逐时数据.

    Args:
        data: One hourly collection or aligned hourly collections.
            一个逐时数据集合, 或时间对齐的多个逐时数据集合.
        suns: Sun objects whose datetimes define the filter.
            用它们的时刻筛选数据的太阳对象.

    Returns:
        One filtered hourly collection when one collection is supplied,
        otherwise a tuple of filtered hourly collections.
        输入一个逐时数据集合时返回一个, 否则返回 tuple.
    """
    if isinstance(
        data,
        (
            HourlyContinuousCollection,
            HourlyDiscontinuousCollection,
        ),
    ):
        data_collections: Tuple["HourlyDataCollection", ...] = (data,)
    else:
        data_collections = tuple(data)

    sun_moys = tuple(
        cast("DateTime", sun.datetime).moy
        for sun in suns
    )

    aligned_data: List["HourlyDataCollection"] = []
    for data_collection in data_collections:
        aligned_data.append(
            data_collection.filter_by_moys(sun_moys)
        )

    return aligned_data[0] if len(aligned_data) == 1 else tuple(aligned_data)
