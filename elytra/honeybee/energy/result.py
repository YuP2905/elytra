"""Read the result files of EnergyPlus.

读取 EnergyPlus 的结果文件.
"""

from __future__ import annotations
from typing import (
    Dict,
    List,
    Optional,
    Sequence,
    Tuple,
    Union,
    cast,
    TYPE_CHECKING,
)
if TYPE_CHECKING:
    from os import PathLike
    from .typing import (
        SqlResultItem,
        SqlResultList,
        EnergyOutputResult,
        EnergyResultMap,
        FaceResultMap,
        ComfortResultMap,
        EnergyDataCollection,
        EUIResult,
        HVACSizingCell,
        HVACSizingResult,
        TabularCell,
        TabularDataResult,
        ZoneSizingResult,
    )

from honeybee.search import filter_array_by_keywords
from honeybee_energy.result.rdd import RDD
from honeybee_energy.result.zsz import ZSZ
from honeybee_energy.result.eui import eui_from_sql
from ladybug.datacollection import BaseCollection
from ladybug.sql import SQLiteResult
from pathlib import Path
from tqdm import tqdm

import numpy as np

from ...logger import logger
from .config import (
    ENERGY_OUTPUTS,
    FACE_OUTPUTS,
    OPAQUE_ENERGY_FLOW_OUTPUT,
    WINDOW_LOSS_ENERGY_OUTPUT,
    WINDOW_GAIN_ENERGY_OUTPUT,
    COMFORT_OUTPUTS,
)
from .typing import (
    EnergyResultName,
    FaceResultName,
)


def load_custom_result(
    sql_path: Union[str, "PathLike[str]"],
    output_names: Sequence[str],
) -> "EnergyOutputResult":
    """Load custom EnergyPlus time-series outputs from an SQL file.

    从 SQL 文件读取指定的 EnergyPlus 输出.

    Args:
        sql_path: EnergyPlus SQL result file.
            EnergyPlus 的 SQL 结果文件.
        output_names: EnergyPlus output variable names to request.
            要读取的 EnergyPlus 输出变量名称.

    Returns:
        Float32 array for scalar values, or Ladybug data collections for
        time-series values.
        单个数值返回 float32 数组, 时间序列返回 Ladybug 数据集合.
    """
    sql_obj = SQLiteResult(str(Path(sql_path)))
    res = cast(
        "SqlResultList",
        sql_obj.data_collections_by_output_name(output_names),
    )
    return format_sql_result(res)


def load_result_dictionary(
    rdd_path: Union[str, "PathLike[str]"],
    keywords: Sequence[str] = (),
    join_words: bool = False,
) -> Tuple[str, ...]:
    """Read requestable EnergyPlus output names from an RDD file.

    从 RDD 文件读取可以请求的 EnergyPlus 输出名称.

    Args:
        rdd_path: EnergyPlus RDD result dictionary file.
            EnergyPlus 的 RDD 文件, 列出所有可用的输出.
        keywords: Optional keywords used to filter output names.
            可选, 用于筛选输出名称的关键词.
        join_words: Whether each keyword string should be treated as a phrase.
            是否把每个关键词当作完整的短语匹配.

    Returns:
        EnergyPlus output names that can be used by custom simulation output.
        可以用于 ``custom_simulation_output`` 的 EnergyPlus 输出名称.
    """
    rdd = RDD(str(Path(rdd_path)))
    raw_output_names = rdd.output_names
    if raw_output_names is None:
        return ()

    output_names = cast(
        Tuple[str, ...],
        tuple(raw_output_names),
    )
    if len(keywords) == 0:
        return output_names

    return cast(
        Tuple[str, ...],
        tuple(
            filter_array_by_keywords(
                output_names,
                keywords,
                not join_words,
            )
        ),
    )


def load_tabular_data(
    sql_path: Union[str, "PathLike[str]"],
    table_name: str,
) -> "TabularDataResult":
    """Load a Summary Report table from an EnergyPlus SQL file.

    从 EnergyPlus 的 SQL 文件读取一张汇总报告表格.

    Args:
        sql_path: EnergyPlus SQL result file.
            EnergyPlus 的 SQL 结果文件.
        table_name: Summary Report table name.
            汇总报告里的表格名称.

    Returns:
        Table values, row names, and column names.
        表格数值, 行名和列名.
    """
    sql_obj = SQLiteResult(str(Path(sql_path)))
    results = cast(
        Dict[str, Sequence["TabularCell"]],
        sql_obj.tabular_data_by_name(table_name),
    )
    return {
        "values": tuple(
            tuple(row)
            for row in results.values()
        ),
        "row_names": tuple(results.keys()),
        "column_names": tuple(
            cast(
                Sequence[str],
                sql_obj.tabular_column_names(table_name),
            )
        ),
    }


def load_hvac_sizing(
    sql_path: Union[str, "PathLike[str]"],
    component_type: Optional[str] = None,
) -> "HVACSizingResult":
    """Load zone peak loads and HVAC component sizing results from SQL.

    从 SQL 文件读取热区峰值负荷和 HVAC 设备容量.

    Args:
        sql_path: EnergyPlus SQL result file.
            EnergyPlus 的 SQL 结果文件.
        component_type: Optional HVAC component type used to filter components.
            可选, 只读取这种类型的 HVAC 设备.

    Returns:
        Zone peak cooling and heating loads, component types, component
        property names, and component sizing values.
        热区的制冷和采暖峰值负荷, 设备类型, 设备属性名称和设备容量.
    """
    sql_obj = SQLiteResult(str(Path(sql_path)))
    zone_cooling_sizes = sql_obj.zone_cooling_sizes
    zone_heating_sizes = sql_obj.zone_heating_sizes

    if component_type is None:
        component_types = tuple(
            cast(
                Sequence[str],
                sql_obj.component_types,
            )
        )
        component_sizes = sql_obj.component_sizes
    else:
        component_types = (component_type,)
        component_sizes = sql_obj.component_sizes_by_type(component_type)

    return {
        "zone_names": tuple(
            zone_size.zone_name
            for zone_size in zone_cooling_sizes
        ),
        "zone_peak_cool": tuple(
            float(zone_size.calculated_design_load)
            for zone_size in zone_cooling_sizes
        ),
        "zone_peak_heat": tuple(
            float(zone_size.calculated_design_load)
            for zone_size in zone_heating_sizes
        ),
        "component_types": component_types,
        "component_properties": tuple(
            tuple(
                str(description)
                for description in component_size.descriptions
            )
            for component_size in component_sizes
        ),
        "component_values": tuple(
            tuple(
                cast(
                    "HVACSizingCell",
                    value,
                )
                for value in component_size.values
            )
            for component_size in component_sizes
        ),
    }


def load_zone_sizing(
    zsz_path: Union[str, "PathLike[str]"],
) -> "ZoneSizingResult":
    """Load zone sizing design-day cooling and heating load collections.

    读取热区在设计日的制冷和采暖负荷.

    Args:
        zsz_path: EnergyPlus zone sizing CSV file.
            EnergyPlus 的热区 sizing CSV 文件.

    Returns:
        Cooling load collections and heating load collections.
        制冷负荷和采暖负荷的数据集合.
    """
    zsz = ZSZ(str(Path(zsz_path)))
    return (
        tuple(
            cast(
                List["EnergyDataCollection"],
                zsz.cooling_load_data,
            )
        ),
        tuple(
            cast(
                List["EnergyDataCollection"],
                zsz.heating_load_data,
            )
        ),
    )


def format_sql_result(
    res: "SqlResultList",
) -> "EnergyOutputResult":
    """Format a Honeybee SQL query result.

    转换从 SQL 文件查询到的结果.

    Args:
        res: Raw SQL query result values from Ladybug SQL.
            Ladybug 从 SQL 文件查询到的原始结果.

    Returns:
        Float32 array for scalar values, or Ladybug data collections for
        time-series values.
        单个数值返回 float32 数组, 时间序列返回 Ladybug 数据集合.
    """
    if not res:
        return np.asarray(
            [],
            dtype=np.float32,
        )

    if isinstance(res[0], float):
        return np.asarray(
            res,
            dtype=np.float32,
        )

    if isinstance(res[0], BaseCollection):
        return cast(
            List["EnergyDataCollection"],
            res,
        )

    raise ValueError(
        f"Unexpected result type: {type(res[0])}"
    )

def _separate_service_hot_water(
    results: "EnergyResultMap",
) -> None:
    """Move the water heaters of service hot water from heating to hot water.

    EnergyPlus reports them under the same names as space heating. As in the
    official Grasshopper component "HB Read Room Energy Result", their energy use
    replaces the heat that the rooms take from the hot water.

    把生活热水的热水器从采暖移到热水. EnergyPlus 输出的热水器能耗和房间采暖同名.
    和官方 Grasshopper 组件 "HB Read Room Energy Result" 相同,
    用热水器的能耗代替房间所用热水的热量.

    Args:
        results: Room results, changed in place.
            房间结果, 直接修改原对象.

    Returns:
        None.
    """
    heating = results.get(EnergyResultName.HEATING)
    # shortcut: annual values have no equipment name, so the water heaters stay
    # in heating; use monthly or finer results to separate them.
    # 全年结果没有设备名称, 所以热水器仍算在采暖里. 用逐月或更细的结果才能分开.
    if not isinstance(heating, list):
        return

    space_heating: List["EnergyDataCollection"] = []
    water_heaters: List["EnergyDataCollection"] = []
    for data in heating:
        metadata = cast(
            Dict[str, str],
            data.header.metadata,
        )
        # Honeybee names all equipment of service hot water like this.
        # Honeybee 给生活热水的所有设备都加上这个前缀.
        is_water_heater = metadata.get("System", "").startswith("SHW ")
        (water_heaters if is_water_heater else space_heating).append(data)

    if not water_heaters:
        return

    results[EnergyResultName.HOT_WATER] = water_heaters
    if space_heating:
        results[EnergyResultName.HEATING] = space_heating
    else:
        del results[EnergyResultName.HEATING]


def load_energy_sql_room_results(
    sql_path: Union[str, "PathLike[str]"],
    is_processing_print: bool = True,
) -> "EnergyResultMap":
    """Load room-level energy use results from an EnergyPlus SQL file.

    从 EnergyPlus 的 SQL 文件读取各房间的能耗结果.

    Args:
        sql_path: EnergyPlus SQL result file.
            EnergyPlus 的 SQL 结果文件.
        is_processing_print: Whether to print missing output messages.
            缺少某项输出时是否显示日志.

    Returns:
        Energy result names mapped to numeric arrays or Ladybug data
        collections. ``hot_water`` is the energy use of the water heaters. Without
        them, it is the heat of the hot water that the rooms use.
        以能耗名称为键, 值为数组或 Ladybug 数据集合. ``hot_water`` 是热水器的能耗,
        没有热水器时是房间所用热水的热量.
    """
    sql_path = Path(sql_path)

    if not sql_path.exists():
        raise FileNotFoundError(f"SQL file not found: {sql_path}")

    if not sql_path.is_file():
        raise ValueError(
            f"Expected a SQL file,"
            f" but got a directory: {sql_path}"
        )

    if sql_path.suffix.lower() not in {".sql", }:
        raise ValueError(f"Expected SQL file, got: {sql_path.suffix}")

    sql_obj = SQLiteResult(str(sql_path))

    results: "EnergyResultMap" = {}

    for r_name, o_name in tqdm(
        ENERGY_OUTPUTS.items(),
        desc="Loading Energy Results",
        leave=False,
    ):
        # r_name: result name
        # o_name: output name
        # r_name: 结果名称
        # o_name: 输出名称
        try:
            res = cast(
                "SqlResultList",
                sql_obj.data_collections_by_output_name(o_name),
            )
        except Exception as e:
            logger.error(
                f"Error occurred while loading result '{r_name}': {e}"
            )
            continue

        if not res:
            if is_processing_print:
                logger.info(
                    f"Result '{r_name}' has no data for output names: {o_name}"
                )
            continue

        new_res = format_sql_result(res)
        results[r_name] = new_res

    _separate_service_hot_water(results)
    return results


def _subtract_sql_result_item(
    gain: "SqlResultItem",
    loss: "SqlResultItem",
) -> "SqlResultItem":
    """Subtract matching scalar or collection SQL result values.

    计算一项得热减去对应的失热.

    Args:
        gain: Window gain result item.
            一项窗户得热结果.
        loss: Window loss result item.
            一项窗户失热结果.

    Returns:
        Energy flow item computed as gain minus loss.
        热流, 即得热减去失热.
    """
    if isinstance(gain, float) and isinstance(loss, float):
        return gain - loss

    if isinstance(gain, BaseCollection) and isinstance(loss, BaseCollection):
        flow = gain - loss
        # The label comes from the gain, but this is gain minus loss.
        # 标签来自得热, 但这里是得热减去失热.
        metadata = cast(
            Dict[str, str],
            flow.header.metadata,
        )
        metadata["type"] = metadata["type"].replace("Gain ", "")
        return flow

    raise ValueError(
        f"Expected gain/loss to have the same type,"
        f" but got {type(gain)} and {type(loss)}."
    )

def load_energy_sql_faces_results(
    sql_path: Union[str, "PathLike[str]"],
    is_processing_print: bool = True,
) -> "FaceResultMap":
    """Load face temperature and energy-flow results from an SQL file.

    从 SQL 文件读取各个面的温度和热流结果.

    Args:
        sql_path: EnergyPlus SQL result file.
            EnergyPlus 的 SQL 结果文件.
        is_processing_print: Whether to print missing output messages.
            缺少某项输出时是否显示日志.

    Returns:
        Face result names mapped to numeric arrays or Ladybug data collections.
        以面的结果名称为键, 值为数组或 Ladybug 数据集合.
    """
    sql_path = Path(sql_path)

    if not sql_path.exists():
        raise FileNotFoundError(f"SQL file not found: {sql_path}")

    if not sql_path.is_file():
        raise ValueError(
            f"Expected a SQL file,"
            f" but got a directory: {sql_path}"
        )

    if sql_path.suffix.lower() not in {".sql", }:
        raise ValueError(f"Expected SQL file, got: {sql_path.suffix}")

    sql_obj = SQLiteResult(str(sql_path))

    results: "FaceResultMap" = {}
    for r_name, o_name in tqdm(
        FACE_OUTPUTS.items(),
        desc="Loading Face Results",
        leave=False
    ):
        try:
            res = cast(
                "SqlResultList",
                sql_obj.data_collections_by_output_name(o_name),
            )
        except Exception as e:
            logger.error(
                f"Error occurred while loading result '{r_name}': {e}"
            )
            continue

        if not res:
            if is_processing_print:
                logger.info(
                    f"Result '{r_name}' has no data for output names: {o_name}"
                )
            continue

        results[r_name] = format_sql_result(res)

    try:
        opaque_energy_flow = cast(
            "SqlResultList",
            sql_obj.data_collections_by_output_name(
                OPAQUE_ENERGY_FLOW_OUTPUT,
            )
        )
        window_loss = cast(
            "SqlResultList",
            sql_obj.data_collections_by_output_name(
                WINDOW_LOSS_ENERGY_OUTPUT,
            )
        )
        window_gain = cast(
            "SqlResultList",
            sql_obj.data_collections_by_output_name(
                WINDOW_GAIN_ENERGY_OUTPUT,
            )
        )
    except Exception as e:
        logger.error(
            f"Error occurred while loading face energy flow results: {e}"
        )
        return results

    # Each window has one gain and one loss.
    # 每扇窗户有一项得热和一项失热.
    window_energy_flow: "SqlResultList" = []

    if len(window_gain) == len(window_loss):
        for gain, loss in zip(window_gain, window_loss):
            window_energy_flow.append(
                _subtract_sql_result_item(
                    gain,
                    loss
                )
            )
    elif is_processing_print:
        logger.warning(
            f"Window gain/loss length mismatch: "
            f"gain={len(window_gain)}, loss={len(window_loss)}"
        )

    face_energy_flow: "SqlResultList" = [
        *opaque_energy_flow,
        *window_energy_flow,
    ]

    if face_energy_flow:
        results[FaceResultName.FACE_ENERGY_FLOW] = format_sql_result(
            face_energy_flow
        )

    return results

def load_energy_sql_comfort_results(
    sql_path: Union[str, "PathLike[str]"],
    is_processing_print: bool = True,
) -> "ComfortResultMap":
    """Load zone comfort results from an EnergyPlus SQL file.

    从 EnergyPlus 的 SQL 文件读取热区的舒适度结果.

    Args:
        sql_path: EnergyPlus SQL result file.
            EnergyPlus 的 SQL 结果文件.
        is_processing_print: Whether to print missing output messages.
            缺少某项输出时是否显示日志.

    Returns:
        Comfort result names mapped to numeric arrays or Ladybug data
        collections.
        以舒适度结果名称为键, 值为数组或 Ladybug 数据集合.
    """
    sql_path = Path(sql_path)

    if not sql_path.exists():
        raise FileNotFoundError(f"SQL file not found: {sql_path}")

    if not sql_path.is_file():
        raise ValueError(
            f"Expected a SQL file,"
            f" but got a directory: {sql_path}"
        )

    if sql_path.suffix.lower() not in {".sql", }:
        raise ValueError(f"Expected SQL file, got: {sql_path.suffix}")

    sql_obj = SQLiteResult(str(sql_path))
    results: "ComfortResultMap" = {}

    for r_name, o_name in COMFORT_OUTPUTS.items():
        try:
            res = cast(
                "SqlResultList",
                sql_obj.data_collections_by_output_name(o_name),
            )
        except Exception as e:
            logger.error(
                f"Error occurred while loading comfort result '{r_name}': {e}"
            )
            continue

        if not res:
            if is_processing_print:
                logger.info(
                    f"Result '{r_name}' has no data for output names: {o_name}"
                )
            continue

        results[r_name] = format_sql_result(res)

    return results

def load_eui(
    sql_path: Union[str, "PathLike[str]"],
) -> "EUIResult":
    """Load Energy Use Intensity summary values from an SQL file.

    从 SQL 文件读取单位面积能耗 (EUI) 的汇总结果.

    Args:
        sql_path: EnergyPlus SQL result file.
            EnergyPlus 的 SQL 结果文件.

    Returns:
        EUI summary values including floor areas, total energy, and end uses.
        EUI 汇总结果, 包含建筑面积, 总能耗和分项能耗.
    """

    sql_path = Path(sql_path)
    if not sql_path.exists():
        raise FileNotFoundError(
            f"SQL file not found: {sql_path}"
        )

    if not sql_path.is_file():
        raise ValueError(
            f"Expected a SQL file, but got a directory: {sql_path}"
        )

    if sql_path.suffix.lower() not in {".sql", ".db", ".sqlite"}:
        raise ValueError(
            f"Expected SQL file, got: {sql_path.suffix}"
        )

    result = eui_from_sql(str(sql_path))
    return cast(
        "EUIResult",
        result,
    )
