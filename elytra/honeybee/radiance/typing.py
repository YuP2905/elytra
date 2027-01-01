"""Types of the Radiance simulation: inputs, result files, and results.

Radiance 模拟的类型: 输入, 结果文件和结果.
"""

from __future__ import annotations
from typing import (
    Dict,
    List,
    Literal,
    NotRequired,
    Sequence,
    Tuple,
    TypedDict,
    Union,
    TYPE_CHECKING,
)
from pathlib import Path
from numpy.typing import NDArray
import numpy as np

if TYPE_CHECKING:
    from os import PathLike
    from honeybee_energy.schedule.fixedinterval import ScheduleFixedInterval
    from honeybee_energy.schedule.ruleset import ScheduleRuleset
    from honeybee_radiance.lightsource.sky import (
        CIE,
        ClimateBased,
        CertainIrradiance,
    )
    from ladybug.datacollection import HourlyContinuousCollection
    from ladybug.wea import Wea


# Keys of RECIPE_TYPES in config.py.
# config.py 里 RECIPE_TYPES 的键.
type RecipeType = Literal[
    "0",
    "1",
    "2",
    "rtrace",
    "rpict",
    "rfluxmtx",
    "point-in-time-grid",
    "point-in-time-image",
    "daylight-factor",
    "annual",
]

# Keys of DETAIL_LEVELS in config.py.
# config.py 里 DETAIL_LEVELS 的键.
type DetailLevel = Literal[
    "0",
    "1",
    "2",
    "low",
    "medium",
    "high",
]

type RadianceOptionValue = Union[int, float]
# Values of one parameter for low, medium, and high detail.
# 一个参数在 low, medium, high 精度下的值.
type RadianceOptionTuple = Tuple[
    RadianceOptionValue,
    RadianceOptionValue,
    RadianceOptionValue,
]
type RadianceOptionValues = Dict[str, RadianceOptionValue]
type AnnualResultFiles = List[Path]
# Schedules that the metrics accept.
# 采光指标可用的时间表.
type ScheduleInput = Union[
    Sequence[float],
    NDArray[np.float32],
    NDArray[np.float64],
    str,
    "PathLike[str]",
    "HourlyContinuousCollection",
    "ScheduleRuleset",
    "ScheduleFixedInterval",
]
# Schedules that a recipe accepts, without plain numbers.
# recipe 可用的时间表, 不包括数值序列.
type SimulationScheduleInput = Union[
    str,
    "PathLike[str]",
    "HourlyContinuousCollection",
    "ScheduleRuleset",
    "ScheduleFixedInterval",
]
# WEA file, EPW file, or Wea object.
# WEA 文件, EPW 文件或 Wea 对象.
type WeatherInput = Union[
    str,
    "PathLike[str]",
    "Wea",
]
# Sky object, or its description as text.
# 天空对象, 或描述天空的文字.
type SkyInput = Union[
    str,
    "CIE",
    "ClimateBased",
    "CertainIrradiance",
]
# 0: illuminance, 1: irradiance, 2: luminance, 3: radiance.
# 0: 照度, 1: 辐照度, 2: 亮度, 3: 辐亮度.
type PointInTimeMetric = Union[
    Literal[0],
    Literal[1],
    Literal[2],
    Literal[3],
    Literal["0"],
    Literal["1"],
    Literal["2"],
    Literal["3"],
    Literal["illuminance"],
    Literal["irradiance"],
    Literal["luminance"],
    Literal["radiance"],
]
# solar: whole solar spectrum, visible: only visible light.
# solar: 全部太阳光谱, visible: 只有可见光.
type IrradianceOutputType = Literal[
    "solar",
    "visible",
]


class AnnualGroupResult(TypedDict):
    """Result files of one aperture group.

    一个窗组的结果文件.
    """

    light_path: str
    identifier: str
    folder: Path
    total_dir: Path
    direct_dir: Path
    total_npy: AnnualResultFiles
    direct_npy: AnnualResultFiles


class AnnualResult(TypedDict):
    """Result folders and files of ``run_annual``.

    ``run_annual`` 的结果文件夹和文件.
    """

    project_folder: Path
    simulation_folder: Path
    results: Path
    metrics: Path
    aperture_groups: Dict[str, AnnualGroupResult]


class AnnualGridData(TypedDict):
    """Hourly total and direct illuminance in lux, by sensor grid.

    逐时总照度和直射照度, 单位 lux, 以传感器网格标识为键.
    """

    total: Dict[str, NDArray[np.float32]]
    direct: Dict[str, NDArray[np.float32]]


class PitResult(TypedDict):
    """Result folders and files of ``run_pit_grid``.

    ``run_pit_grid`` 的结果文件夹和文件.
    """

    project_folder: Path
    simulation_folder: Path
    results: List[Path]
    grids_info: List[Path]
    result_files: Dict[str, Path]


class DaylightFactorResult(TypedDict):
    """Result folders of ``run_daylight_factor``.

    ``run_daylight_factor`` 的结果文件夹.
    """

    project_folder: Path
    simulation_folder: Path
    results: Path


class AnnualIrradianceResult(TypedDict):
    """Result folders of ``run_annual_irradiance``.

    ``run_annual_irradiance`` 的结果文件夹.
    """

    project_folder: Path
    simulation_folder: Path
    results: Path
    results_direct: Path
    average_irradiance: Path
    peak_irradiance: Path
    cumulative_radiation: Path


class CumulativeRadiationResult(TypedDict):
    """Result folders of ``run_cumulative_radiation``.

    ``run_cumulative_radiation`` 的结果文件夹.
    """

    project_folder: Path
    simulation_folder: Path
    average_irradiance: Path
    cumulative_radiation: Path


class DirectSunHoursResult(TypedDict):
    """Result folders of ``run_direct_sun_hours``.

    ``run_direct_sun_hours`` 的结果文件夹.
    """

    project_folder: Path
    simulation_folder: Path
    direct_sun_hours: Path
    cumulative_sun_hours: Path


class SensorGridInfo(TypedDict, total=False):
    """Record of one sensor grid in ``grids_info.json``.

    ``grids_info.json`` 里一个传感器网格的记录.
    """

    full_id: str
    identifier: str
    count: int
    start_ln: NotRequired[int]


class DaylightMetrics(TypedDict):
    """Metrics of one sensor grid, as fractions from 0 to 1 (``ase_hours``: hours).

    一个传感器网格的采光指标, 数值为 0 到 1 的比例 (``ase_hours`` 为小时数).
    """

    da: List[float]
    cda: List[float]
    udi: List[float]
    udi_lower: List[float]
    udi_upper: List[float]
    ase_hours: List[float]
    sda: float
    ase: float


type GridMetrics = Dict[str, DaylightMetrics]  # Key: sensor grid. 键: 传感器网格.
type AnnualMetrics = Dict[str, GridMetrics]  # Key: aperture group. 键: 窗组.
type AnnualRawResults = Dict[str, AnnualGridData]  # Key: aperture group. 键: 窗组.
type AnnualMetricResults = Dict[str, Dict[str, NDArray[np.float32]]]
