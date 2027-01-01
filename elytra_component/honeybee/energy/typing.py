"""Types of the energy simulation: options, result files, and results.

能耗模拟的类型: 选项, 结果文件和结果.
"""

from __future__ import annotations
from typing import (
    List,
    Tuple,
    Union,
    Dict,
    Literal,
    Mapping,
    Optional,
    TypedDict,
    TYPE_CHECKING,
)
if TYPE_CHECKING:
    from numpy.typing import NDArray
    from ladybug.datacollection import (
        DailyCollection,
        HourlyContinuousCollection,
        MonthlyCollection,
    )


from pathlib import Path
from enum import StrEnum
import numpy as np

# Values for the arguments of an OpenStudio measure.
# OpenStudio measure 的参数值.
type MeasureArgumentValue = Union[str, int, float, bool]
type MeasureArgumentValues = Mapping[str, MeasureArgumentValue]

# All: also the heat that the zone loses. Total: sensible and latent load.
# All: 还包括热区损失的热量. Total: 显热和潜热负荷.
type LoadType = Literal[
    "All",
    "Total",
    "Sensible",
    "Latent",
]
# Time between two results of EnergyPlus.
# EnergyPlus 输出结果的时间间隔.
type ReportFrequency = Literal[
    "Annual",
    "Monthly",
    "Daily",
    "Hourly",
    "Timestep",
]
# Terrain around the building, which changes the wind speed.
# 建筑周围的地形, 影响风速.
type TerrainValues = Literal["Ocean", "Country", "Suburbs", "City", "Urban"]

# Efficiency standards of OpenStudio.
# OpenStudio 的节能标准.
type EfficiencyStandards = Literal[
    "DOE_Ref_Pre_1980",
    "DOE_Ref_1980_2004",
    "ASHRAE_2004",
    "ASHRAE_2007",
    "ASHRAE_2010",
    "ASHRAE_2013",
    "ASHRAE_2016",
    "ASHRAE_2019",
]

# The same standards and their short names, see EFF_STANDARDS in config.py.
# 同样的标准和它们的简写, 见 config.py 的 EFF_STANDARDS.
type EfficiencyStandardKeys = Literal[
    # "DOE_Ref_Pre_1980",
    # "DOE_Ref_1980_2004",
    # "ASHRAE_2004",
    # "ASHRAE_2007",
    # "ASHRAE_2010",
    # "ASHRAE_2013",
    # "ASHRAE_2016",
    # "ASHRAE_2019",
    EfficiencyStandards,
    "pre_1980",
    "1980_2004",
    "2004",
    "2007",
    "2010",
    "2013",
    "2016",
    "2019",
]


# Numbers and names, see SOLAR_DISTRIBUTIONS in config.py.
# 编号和名称, 见 config.py 的 SOLAR_DISTRIBUTIONS.
type SolarDistributionKeys = Literal[
    "0",
    "1",
    "2",
    "3",
    "4",
    "MinimalShadowing",
    "FullExterior",
    "FullInteriorAndExterior",
    "FullExteriorWithReflections",
    "FullInteriorAndExteriorWithReflections",
]


type SolarDistributionValues = Literal[
    "MinimalShadowing",
    "FullExterior",
    "FullInteriorAndExterior",
    "FullExteriorWithReflections",
    "FullInteriorAndExteriorWithReflections",
]

# Shadow calculation: PolygonClipping on the CPU, PixelCounting on the GPU.
# 阴影计算: PolygonClipping 使用 CPU, PixelCounting 使用 GPU.
type CalculationMethod = Literal[
    "PolygonClipping",
    "PixelCounting",
]

# Update of the shadows: after some days, or in every timestep.
# 阴影更新: 每隔几天一次, 或每个时间步一次.
type UpdateMethod = Literal[
    "Periodic",
    "Timestep",
]


class SimulationFiles(TypedDict):
    """Files that ``write_hbjson_2_osm`` creates.

    ``write_hbjson_2_osm`` 生成的文件.
    """

    osm: Path
    osw: Optional[Path]
    idf: Optional[Path]
    sim_params: Optional[Path]

class EnergySimulationResult(TypedDict):
    """Result files of ``run_energy_simulation``.

    ``run_energy_simulation`` 的结果文件.
    """

    osm: Path
    idf: Path
    sql: Path
    zsz: Optional[Path]
    rdd: Optional[Path]
    html: Optional[Path]
    err: Optional[Path]

class RunIDFResult(TypedDict):
    """Result files of ``run_idf_simulation``.

    ``run_idf_simulation`` 的结果文件.
    """

    sql: Path
    zsz: Optional[Path]
    rdd: Optional[Path]
    html: Optional[Path]

class RunOSWResult(TypedDict):
    """Result files of ``run_osw_simulation``.

    ``run_osw_simulation`` 的结果文件.
    """

    osm: Path
    idf: Path
    sql: Path
    zsz: Optional[Path]
    rdd: Optional[Path]
    html: Optional[Path]


class RunOSMResult(TypedDict):
    """Result files of ``run_osm_simulation``.

    ``run_osm_simulation`` 的结果文件.
    """

    idf: Path
    sql: Path
    zsz: Optional[Path]
    rdd: Optional[Path]
    html: Optional[Path]


class EnergyResultName(StrEnum):
    """Names of the room results.

    房间结果的名称.
    """

    COOLING = "cooling"
    HEATING = "heating"
    LIGHTING = "lighting"
    ELECTRIC_EQUIP = "electric_equip"
    GAS_EQUIP = "gas_equip"
    PROCESS = "process"
    HOT_WATER = "hot_water"
    FAN_ELECTRIC = "fan_electric"
    PUMP_ELECTRIC = "pump_electric"
    PEOPLE_GAIN = "people_gain"
    SOLAR_GAIN = "solar_gain"
    INFIL_GAIN = "infil_gain"
    INFIL_LOSS = "infil_loss"
    VENT_LOSS = "vent_loss"
    VENT_GAIN = "vent_gain"
    NAT_VENT_GAIN = "nat_vent_gain"
    NAT_VENT_LOSS = "nat_vent_loss"


class FaceResultName(StrEnum):
    """Names of the face results.

    面的结果名称.
    """

    FACE_INDOOR_TEMP = "face_indoor_temp"
    FACE_OUTDOOR_TEMP = "face_outdoor_temp"
    FACE_ENERGY_FLOW = "face_energy_flow"


class ComfortResultName(StrEnum):
    """Names of the comfort results.

    舒适度结果的名称.
    """

    OPER_TEMP = "oper_temp"
    AIR_TEMP = "air_temp"
    RAD_TEMP = "rad_temp"
    REL_HUMIDITY = "rel_humidity"
    UNMET_HEAT = "unmet_heat"
    UNMET_COOL = "unmet_cool"


# Results with a time.
# 带时间的结果.
type EnergyDataCollection = Union[
    "DailyCollection",
    "HourlyContinuousCollection",
    "MonthlyCollection",
]

# An annual result is only a number.
# 全年结果只是一个数值.
type SqlResultItem = Union[
    float,
    EnergyDataCollection,
]
type SqlResultList = List[SqlResultItem]

type EnergyOutputResult = Union[
    "NDArray[np.float32]",
    List[EnergyDataCollection],
]

type EnergyResultMap = Dict[
    EnergyResultName,
    EnergyOutputResult,
]

type FaceResultMap = Dict[
    FaceResultName,
    EnergyOutputResult,
]

type ComfortResultMap = Dict[
    ComfortResultName,
    EnergyOutputResult,
]

# Energy use intensity of each end use in kWh/m2.
# 各分项的单位面积能耗, 单位 kWh/m2.
type EUIEndUses = Mapping[str, float]

class EUIResult(TypedDict):
    """Energy use intensity in kWh/m2, total energy in kWh, and areas in m2.

    单位面积能耗 (kWh/m2), 总能耗 (kWh) 和面积 (m2).
    """

    eui: float
    total_floor_area: float
    conditioned_floor_area: float
    total_energy: float
    end_uses: EUIEndUses


type TabularCell = Union[str, int, float, None]
type TabularRow = Tuple[TabularCell, ...]


class TabularDataResult(TypedDict):
    """One table of a summary report.

    一张汇总报告表格.
    """

    values: Tuple[TabularRow, ...]
    row_names: Tuple[str, ...]
    column_names: Tuple[str, ...]


type HVACSizingCell = Union[str, int, float, None]
type HVACSizingRow = Tuple[HVACSizingCell, ...]


class HVACSizingResult(TypedDict):
    """Peak loads of the zones and sizes of the HVAC components.

    热区峰值负荷和 HVAC 设备容量.
    """

    zone_names: Tuple[str, ...]
    zone_peak_cool: Tuple[float, ...]
    zone_peak_heat: Tuple[float, ...]
    component_types: Tuple[str, ...]
    component_properties: Tuple[Tuple[str, ...], ...]
    component_values: Tuple[HVACSizingRow, ...]


# Cooling loads and heating loads.
# 制冷负荷和采暖负荷.
type ZoneSizingResult = Tuple[
    Tuple[EnergyDataCollection, ...],
    Tuple[EnergyDataCollection, ...],
]
