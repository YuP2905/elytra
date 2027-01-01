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

type MeasureArgumentValue = Union[str, int, float, bool]
type MeasureArgumentValues = Mapping[str, MeasureArgumentValue]

type LoadType = Literal[
    "All",
    "Total",
    "Sensible",
    "Latent",
]
type ReportFrequency = Literal[
    "Annual",
    "Monthly",
    "Daily",
    "Hourly",
    "Timestep",
]
type TerrainValues = Literal["Ocean", "Country", "Suburbs", "City", "Urban"]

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

type CalculationMethod = Literal[
    "PolygonClipping",
    "PixelCounting",
]

type UpdateMethod = Literal[
    "Periodic",
    "Timestep",
]


class SimulationFiles(TypedDict):
    osm: Path
    osw: Optional[Path]
    idf: Optional[Path]
    sim_params: Optional[Path]

class EnergySimulationResult(TypedDict):
    osm: Path
    idf: Path
    sql: Path
    zsz: Optional[Path]
    rdd: Optional[Path]
    html: Optional[Path]
    err: Optional[Path]

class RunIDFResult(TypedDict):
    sql: Path
    zsz: Optional[Path]
    rdd: Optional[Path]
    html: Optional[Path]

class RunOSWResult(TypedDict):
    osm: Path
    idf: Path
    sql: Path
    zsz: Optional[Path]
    rdd: Optional[Path]
    html: Optional[Path]


class RunOSMResult(TypedDict):
    idf: Path
    sql: Path
    zsz: Optional[Path]
    rdd: Optional[Path]
    html: Optional[Path]


class EnergyResultName(StrEnum):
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
    FACE_INDOOR_TEMP = "face_indoor_temp"
    FACE_OUTDOOR_TEMP = "face_outdoor_temp"
    FACE_ENERGY_FLOW = "face_energy_flow"


class ComfortResultName(StrEnum):
    OPER_TEMP = "oper_temp"
    AIR_TEMP = "air_temp"
    RAD_TEMP = "rad_temp"
    REL_HUMIDITY = "rel_humidity"
    UNMET_HEAT = "unmet_heat"
    UNMET_COOL = "unmet_cool"


type EnergyDataCollection = Union[
    "DailyCollection",
    "HourlyContinuousCollection",
    "MonthlyCollection",
]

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

type EUIEndUses = Mapping[str, float]

class EUIResult(TypedDict):
    eui: float
    total_floor_area: float
    conditioned_floor_area: float
    total_energy: float
    end_uses: EUIEndUses


type TabularCell = Union[str, int, float, None]
type TabularRow = Tuple[TabularCell, ...]


class TabularDataResult(TypedDict):
    values: Tuple[TabularRow, ...]
    row_names: Tuple[str, ...]
    column_names: Tuple[str, ...]


type HVACSizingCell = Union[str, int, float, None]
type HVACSizingRow = Tuple[HVACSizingCell, ...]


class HVACSizingResult(TypedDict):
    zone_names: Tuple[str, ...]
    zone_peak_cool: Tuple[float, ...]
    zone_peak_heat: Tuple[float, ...]
    component_types: Tuple[str, ...]
    component_properties: Tuple[Tuple[str, ...], ...]
    component_values: Tuple[HVACSizingRow, ...]


type ZoneSizingResult = Tuple[
    Tuple[EnergyDataCollection, ...],
    Tuple[EnergyDataCollection, ...],
]
