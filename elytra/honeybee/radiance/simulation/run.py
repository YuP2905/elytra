"""Run the Radiance recipes of lbt-recipes.

运行 lbt-recipes 的 Radiance recipe.
"""

from __future__ import annotations

import ast
from collections import Counter
import os
from os import PathLike
from pathlib import Path
import re
from shutil import rmtree, which
from sysconfig import get_path
from typing import (
    Callable,
    Dict,
    NoReturn,
    Optional,
    List,
    Tuple,
    Union,
    cast,
    TYPE_CHECKING,
)

if TYPE_CHECKING:
    from ..typing import (
        AnnualGroupResult,
        AnnualIrradianceResult,
        AnnualResult,
        CumulativeRadiationResult,
        DaylightFactorResult,
        DirectSunHoursResult,
        IrradianceOutputType,
        PitResult,
        PointInTimeMetric,
        SkyInput,
        SimulationScheduleInput,
        WeatherInput,
    )

from honeybee_radiance.config import folders as radiance_folders
from ladybug.wea import Wea
from lbt_recipes.recipe import Recipe
from lbt_recipes.settings import RecipeSettings
from lbt_recipes.version import check_radiance_date
from pollination_handlers.inputs.helper import write_sch_values_to_csv
from tqdm import tqdm

from ..._warning import RADIANCE_RULES, message_level
from ...core.config import recipe_environment
from ...core.engine import delete_paths, run_engine
from ..config import (
    DEFAULT_ANNUAL_DAYLIGHT_RADIANCE_PARAMETERS,
    DEFAULT_ANNUAL_DAYLIGHT_THRESHOLDS,
    DEFAULT_ANNUAL_IRRADIANCE_RADIANCE_PARAMETERS,
    DEFAULT_CUMULATIVE_RADIATION_RADIANCE_PARAMETERS,
    DEFAULT_DAYLIGHT_FACTOR_RADIANCE_PARAMETERS,
    DEFAULT_POINT_IN_TIME_GRID_RADIANCE_PARAMETERS,
)
from ..schedule import schedule_array

# Upstream prefers the queenbee of the Ladybug Tools installation, which runs the
# recipes with other package versions than this environment.
# 官方代码优先使用 Ladybug Tools 安装文件夹里的 queenbee,
# 它运行 recipe 时使用的库版本和本环境不同.
_QUEENBEE_PATH = which(os.path.join(get_path("scripts"), "queenbee"))

# All outputs that the recipes declare. The rest of a simulation folder belongs to
# the single steps, and is often larger than the results.
# recipe 声明的全部输出. 模拟文件夹里的其他内容属于单个步骤, 通常比结果还大.
_RESULT_NAMES = ("results", "metrics", "grid_summary.csv")

# A recipe prints this when a step starts and when it ends.
# recipe 在步骤开始和结束时输出这样的文字.
_STEP = re.compile(r"(Started|\.\.\.finished) running (\w+)")


def _step_count(
    recipe_folder: Path,
) -> int:
    """Count the steps of a recipe before it runs.

    在运行之前统计 recipe 的步骤数.

    Args:
        recipe_folder: Folder with the Python files of the recipe.
            recipe 的 Python 文件所在的文件夹.

    Returns:
        Number of steps that run a program. The others only contain such steps.
        执行程序的步骤数. 其他步骤只是包含这些步骤.
    """
    steps = {
        node.name
        for file in recipe_folder.rglob("*.py")
        for node in ast.parse(file.read_text(encoding="utf-8")).body
        if isinstance(node, ast.ClassDef)
        and any(
            isinstance(method, ast.FunctionDef) and method.name == "command"
            for method in node.body
        )
    }
    return len(steps)


def _recipe_progress() -> Callable[["tqdm[NoReturn]", str], Tuple[int, str]]:
    """Create the function that follows the steps of a recipe.

    A recipe divides the sensors into parts, and runs some steps once for each part.
    Such a step counts as far as its parts are finished.

    创建跟踪 recipe 步骤的函数. recipe 把传感器分成几部分,
    有些步骤会对每一部分各运行一次. 这种步骤按已经完成的部分计入进度.

    Args:
        None.

    Returns:
        Function that updates a progress bar for a line that a recipe prints. It
        returns the level and the text of the message for the log.
        根据 recipe 的一行输出更新进度条的函数, 返回日志级别和日志内容.
    """
    started: "Counter[str]" = Counter()
    finished: "Counter[str]" = Counter()

    def read_line(bar: "tqdm[NoReturn]", line: str) -> Tuple[int, str]:
        # Most lines start with the date, the time, and INFO.
        # 大部分行以日期, 时间和 INFO 开头.
        text = line.split(" INFO: ", 1)[-1]
        level = message_level(RADIANCE_RULES, text)
        step = _STEP.match(text)
        if step is None:
            return level, text
        (started if step[1] == "Started" else finished)[step[2]] += 1

        done = round(sum(finished[name] / started[name] for name in started), 1)
        # Another part can start after the first ones finish, so never go back.
        # 第一批部分完成后, 可能还有其他部分开始, 所以进度不后退.
        bar.n = max(bar.n, int(done) if done.is_integer() else done)
        running = ", ".join(
            name if started[name] == 1 else f"{name} {finished[name]}/{started[name]}"
            for name in started
            if finished[name] < started[name]
        )
        # The name, the numbers, and a short bar need 60 characters.
        # 名称, 数字和较短的进度条需要 60 个字符.
        width = cast(Optional[int], bar.format_dict["ncols"]) or 120
        space = max(width - 60, 3)
        if len(running) > space:
            running = f"{running[:space - 3]}..."
        bar.set_postfix_str(running, refresh=False)
        return level, text

    return read_line


def _npy_files(
    folder: Path,
) -> List[Path]:
    """Return sorted ``.npy`` files from a result folder.

    返回结果文件夹里排序后的 ``.npy`` 文件.

    Args:
        folder: Result folder to search.
            要查找的结果文件夹.

    Returns:
        Sorted ``.npy`` file paths.
        排序后的 ``.npy`` 文件路径.
    """
    return sorted(folder.glob("*.npy"))


def _res_files(
    folder: Path,
) -> Dict[str, Path]:
    """Return Radiance ``.res`` files keyed by file stem.

    返回 Radiance ``.res`` 文件, 以不含扩展名的文件名为键.

    Args:
        folder: Result folder to search.
            要查找的结果文件夹.

    Returns:
        ``.res`` file paths keyed by file stem.
        ``.res`` 文件路径, 以不含扩展名的文件名为键.
    """
    return {
        res_file.stem: res_file
        for res_file in sorted(folder.glob("*.res"))
    }


def _run_recipe(
    recipe: Recipe,
    settings: Optional[RecipeSettings],
    *,
    folder: Optional[Union[str, "PathLike[str]"]],
    radiance_check: bool,
    silent: bool,
    leave: Optional[bool],
) -> Path:
    """Run one lbt-recipes recipe and return its project folder.

    This does the same as ``Recipe.run``, which cannot show a progress bar. Of a
    successful run, only the results stay, unless ``reload_old`` is set. After a
    failure, all files stay.

    运行一个 lbt-recipes 的 recipe, 并返回它的项目文件夹. 作用和 ``Recipe.run`` 相同, 但
    ``Recipe.run`` 不能显示进度条. 成功后只保留结果文件, 设置了 ``reload_old`` 时除外.
    失败后保留所有文件.

    Args:
        recipe: Recipe with all required input values assigned.
            已经设置好所有必需输入的 recipe.
        settings: lbt-recipes run settings.
            lbt-recipes 的运行设置.
        folder: Recipe project folder. It has priority over the one in the settings.
            recipe 的项目文件夹, 优先于设置里的文件夹.
        radiance_check: Check the version of Radiance first.
            是否先检查 Radiance 的版本.
        silent: Hide the log messages. The progress bar stays.
            是否隐藏日志, 进度条仍然显示.
        leave: Whether the finished progress bar stays.
            完成后是否保留进度条.

    Returns:
        Recipe project folder.
        recipe 的项目文件夹.
    """
    if _QUEENBEE_PATH is None:
        raise FileNotFoundError(
            f"The program 'queenbee' was not found in '{get_path('scripts')}'."
        )
    if radiance_check:
        check_radiance_date()
    if settings is None:
        settings = RecipeSettings()
    if folder is None:
        folder = settings.folder
    if folder is None:
        folder = cast(str, recipe.default_project_folder)
    name = cast(str, recipe.name)
    workers = cast(int, settings.workers)

    project_folder = Path(folder).absolute()
    simulation_folder = _simulation_folder(recipe, project_folder)
    # Otherwise the recipe would skip the steps whose files already exist.
    # 否则 recipe 会跳过已有文件的步骤.
    if simulation_folder.is_dir() and not settings.reload_old:
        rmtree(simulation_folder)
    simulation_folder.mkdir(parents=True, exist_ok=True)
    _write_data_inputs(recipe, simulation_folder)
    inputs_file = recipe.write_inputs_json(
        str(simulation_folder),
        cpu_count=workers,
    )

    failure = run_engine(
        name,
        [
            _QUEENBEE_PATH,
            "local",
            "run",
            recipe.path,
            str(simulation_folder),
            "-i",
            inputs_file,
            "--workers",
            str(workers),
            "--env",
            f"PATH={radiance_folders.radbin_path}",
            "--env",
            f"RAYPATH={radiance_folders.radlib_path}",
            # The simulation runs in the folder of its inputs, not in a subfolder.
            # 直接在输入文件所在的文件夹里运行, 不使用子文件夹.
            "--name",
            ".",
            *(
                ["--debug", str(Path(settings.debug_folder).absolute())]
                if settings.debug_folder is not None
                else []
            ),
        ],
        simulation_folder,
        None,
        _recipe_progress(),
        total=_step_count(Path(cast(str, recipe.path))),
        # The exit code is 0 even if a step fails.
        # 即使某个步骤失败, 退出码也是 0.
        success_text="This progress looks :)",
        environment=recipe_environment(),
        silent=silent,
        leave=leave,
    )
    if failure is not None:
        raise RuntimeError(
            f"Radiance recipe '{name}' failed in '{simulation_folder}':\n{failure}"
        )
    if not settings.reload_old:
        delete_paths(
            [
                path
                for path in simulation_folder.iterdir()
                if path.name not in _RESULT_NAMES
            ]
        )
    return project_folder


def _simulation_folder(
    recipe: Recipe,
    project_folder: Path,
) -> Path:
    """Return the simulation folder of a recipe.

    返回 recipe 的模拟文件夹.

    Args:
        recipe: Recipe whose ``simulation_id`` is the name of the folder.
            recipe, 它的 ``simulation_id`` 就是文件夹名称.
        project_folder: Recipe project folder.
            recipe 的项目文件夹.

    Returns:
        Simulation folder path.
        模拟文件夹路径.
    """
    simulation_id = cast(Optional[str], recipe.simulation_id)
    if simulation_id is None:
        raise RuntimeError(
            "Radiance recipe did not return a simulation id."
        )
    return project_folder / simulation_id


def _recipe_weather_value(
    weather: "WeatherInput",
) -> Union[str, Wea]:
    """Return a WEA recipe input value from a Wea object or weather file.

    检查天气输入, 并返回 recipe 可用的值.

    Args:
        weather: Ladybug Wea object, WEA file, or EPW file.
            Ladybug 的 Wea 对象, WEA 文件或 EPW 文件.

    Returns:
        Wea object or validated weather file path string.
        Wea 对象, 或检查过的天气文件路径.
    """
    if isinstance(weather, Wea):
        return weather

    weather_path = Path(weather)
    if not weather_path.is_file() or weather_path.suffix.lower() not in {".wea", ".epw"}:
        raise FileNotFoundError(
            f"WEA input '{weather}' does not exist or is not a valid WEA/EPW file."
        )
    return str(weather_path)


def _write_data_inputs(
    recipe: Recipe,
    simulation_folder: Path,
) -> None:
    """Write the weather and the schedule of a recipe into its simulation folder.

    Upstream first writes them into the temp folder, where different data get the
    same file name. Of two recipes that start at the same time, one could then use
    the data of the other.

    把 recipe 的天气和时间表写入它的模拟文件夹. 官方代码先把它们写入临时文件夹,
    不同的数据会使用相同的文件名. 两个 recipe 同时启动时,
    其中一个可能会用到另一个的数据.

    Args:
        recipe: Recipe with all required input values assigned.
            已经设置好所有必需输入的 recipe.
        simulation_folder: Simulation folder inside the recipe project folder.
            recipe 项目文件夹里的模拟文件夹.

    Returns:
        None.
    """
    for recipe_input in recipe.inputs:
        value = cast(
            Union[Wea, "SimulationScheduleInput", None],
            recipe_input.value,
        )
        if isinstance(value, str) and value.lower().endswith(".epw"):
            value = Wea.from_epw_file(value)

        if isinstance(value, Wea):
            wea_file = simulation_folder / "weather.wea"
            # As upstream, leave out special characters in the name of the city.
            # 和官方代码相同, 去掉城市名称里的特殊字符.
            wea_file.write_text(
                value.to_file_string(),
                encoding="ascii",
                errors="ignore",
            )
            recipe_input.value = str(wea_file)
        elif (
            recipe_input.name == "schedule"
            and value is not None
            and not (isinstance(value, str) and Path(value).is_file())
        ):
            recipe_input.value = write_sch_values_to_csv(
                str(simulation_folder / "schedule.csv"),
                schedule_array(value),
            )


def _annual_groups(
    results_folder: Path,
) -> Dict[str, "AnnualGroupResult"]:
    """Find annual daylight aperture group result folders.

    查找全年采光模拟中每个窗组的结果文件夹.

    Args:
        results_folder: Annual daylight recipe results folder.
            全年采光 recipe 的结果文件夹.

    Returns:
        Aperture group metadata keyed by ``light_path/identifier``.
        每个窗组的结果文件, 以 ``light_path/identifier`` 为键.
    """
    aperture_groups: Dict[str, "AnnualGroupResult"] = {}
    # Folders: <aperture group>/<state>/total. Without such groups, it is
    # __static_apertures__/default/total.
    # 文件夹结构: <窗组>/<状态>/total. 没有窗组时是 __static_apertures__/default/total.
    for total_dir in sorted(results_folder.glob("*/*/total")):
        if not total_dir.is_dir():
            continue

        group_folder = total_dir.parent
        direct_dir = group_folder / "direct"

        light_path = group_folder.parent.name
        identifier = group_folder.name
        group_key = f"{light_path}/{identifier}"
        aperture_groups[group_key] = {
            "light_path": light_path,
            "identifier": identifier,
            "folder": group_folder,
            "total_dir": total_dir,
            "direct_dir": direct_dir,
            "total_npy": _npy_files(total_dir),
            # Only the enhanced recipe writes them.
            # 只有 enhanced recipe 会写这些文件.
            "direct_npy": _npy_files(direct_dir),
        }

    if len(aperture_groups) == 0:
        raise RuntimeError(
            f"No annual daylight aperture group results were found in {results_folder}."
        )

    return aperture_groups


def run_annual(
    hbjson_file: Union[str, "PathLike[str]"],
    weather: "WeatherInput",
    settings: Optional[RecipeSettings] = None,
    north: float = 0.0,
    thresholds: str = DEFAULT_ANNUAL_DAYLIGHT_THRESHOLDS,
    schedule: Optional["SimulationScheduleInput"] = None,
    grid_filter: str = "*",
    radiance_parameters: str = DEFAULT_ANNUAL_DAYLIGHT_RADIANCE_PARAMETERS,
    enhanced: bool = True,
    *,
    folder: Optional[Union[str, "PathLike[str]"]] = None,
    radiance_check: bool = True,
    silent: bool = False,
    leave: Optional[bool] = None,
) -> "AnnualResult":
    """Run annual daylight grid simulation from a Honeybee model and weather data.

    用 Honeybee 模型和天气数据运行全年采光模拟.

    Args:
        hbjson_file: Honeybee model file.
            Honeybee 模型文件 (HBJSON).
        weather: Ladybug Wea object, WEA file, or EPW file.
            Ladybug 的 Wea 对象, WEA 文件或 EPW 文件.
        settings: lbt-recipes run settings.
            lbt-recipes 的运行设置.
        north: North angle in degrees, counterclockwise from the Y-axis.
            北向角, 单位为度, 从 Y 轴逆时针计算.
        thresholds: Illuminance thresholds in lux: ``-t`` for DA, ``-lt`` and ``-ut``
            for UDI.
            照度阈值, 单位 lux: ``-t`` 用于 DA, ``-lt`` 和 ``-ut`` 是 UDI 的下限和上限.
        schedule: Occupancy schedule input accepted by lbt-recipes. Defaults to 8:00 to
            18:00 on all days.
            lbt-recipes 可用的使用时间表, 默认为每天 8:00 到 18:00.
        grid_filter: Sensor grid identifier or pattern.
            传感器网格的标识或匹配模式, ``*`` 表示全部.
        radiance_parameters: Radiance command parameters.
            Radiance 参数.
        enhanced: Use the enhanced annual daylight recipe. The other one does not
            return the direct sunlight, which ASE needs.
            是否使用 enhanced 全年采光 recipe. 另一个 recipe 不输出直射照度,
            而 ASE 需要它.
        folder: Output folder, a different one for each model. The results are in
            its subfolder with the name of the recipe. Defaults to
            ``<simulation folder>/<HBJSON name>``.
            输出文件夹, 每个模型要用不同的文件夹. 结果在以 recipe 名称命名的子文件夹里.
            默认为 ``<simulation folder>/<HBJSON name>``.
        radiance_check: Check the version of Radiance first.
            是否先检查 Radiance 的版本.
        silent: Hide the log messages. The progress bar stays.
            是否隐藏日志, 进度条仍然显示.
        leave: Whether the finished progress bar stays. ``None`` removes it only if
            it is inside another progress bar.
            完成后是否保留进度条. ``None`` 表示只有嵌套在另一个进度条里时才移除.

    Returns:
        Paths and aperture group metadata for the recipe run.
        各结果文件夹的路径和每个窗组的结果文件.
    """
    hbjson_path = Path(hbjson_file)
    if not hbjson_path.is_file() or hbjson_path.suffix.lower() != ".hbjson":
        raise FileNotFoundError(
            f"HBJSON file '{hbjson_file}' does not exist or is not a valid HBJSON file."
        )
    weather_value = _recipe_weather_value(weather)
    if isinstance(weather_value, Wea) and weather_value.timestep != 1:
        raise ValueError("Annual daylight needs a WEA with one value per hour.")

    recipe = Recipe(
        "annual-daylight-enhanced"
        if enhanced
        else "annual-daylight"
    )

    recipe.input_value_by_name(
        "model",
        str(hbjson_path),
    )
    recipe.input_value_by_name(
        "wea",
        weather_value,
    )

    recipe.input_value_by_name(
        "north",
        north,
    )
    recipe.input_value_by_name(
        "thresholds",
        thresholds,
    )
    if schedule is not None:
        recipe.input_value_by_name(
            "schedule",
            str(schedule)
            if isinstance(schedule, (str, PathLike))
            else schedule,
        )

    recipe.input_value_by_name(
        "grid-filter",
        grid_filter,
    )
    recipe.input_value_by_name(
        "radiance-parameters",
        radiance_parameters,
    )

    project_folder = _run_recipe(
        recipe,
        settings,
        folder=folder,
        radiance_check=radiance_check,
        silent=silent,
        leave=leave,
    )
    simulation_folder = _simulation_folder(
        recipe,
        project_folder,
    )

    results_folder = simulation_folder / "results"
    return {
        "project_folder": project_folder,
        "simulation_folder": simulation_folder,
        "results": results_folder,
        "metrics": simulation_folder / "metrics",
        "aperture_groups": _annual_groups(results_folder),
    }


def run_pit_grid(
    hbjson_file: Union[str, "PathLike[str]"],
    sky: "SkyInput",
    settings: Optional[RecipeSettings] = None,
    metric: "PointInTimeMetric" = "illuminance",
    grid_filter: str = "*",
    radiance_parameters: str = DEFAULT_POINT_IN_TIME_GRID_RADIANCE_PARAMETERS,
    *,
    folder: Optional[Union[str, "PathLike[str]"]] = None,
    radiance_check: bool = True,
    silent: bool = False,
    leave: Optional[bool] = None,
) -> "PitResult":
    """Run point-in-time grid simulation from a Honeybee model and sky.

    用 Honeybee 模型和天空模型运行单时刻网格模拟.

    Args:
        hbjson_file: Honeybee model file.
            Honeybee 模型文件 (HBJSON).
        sky: Honeybee Radiance sky input.
            Honeybee Radiance 的天空模型.
        settings: lbt-recipes run settings.
            lbt-recipes 的运行设置.
        metric: Quantity to calculate: illuminance, irradiance, luminance, or radiance.
            要计算的物理量: 照度, 辐照度, 亮度或辐亮度.
        grid_filter: Sensor grid identifier or pattern.
            传感器网格的标识或匹配模式, ``*`` 表示全部.
        radiance_parameters: Radiance command parameters.
            Radiance 参数.
        folder: Output folder, a different one for each model. The results are in
            its subfolder with the name of the recipe. Defaults to
            ``<simulation folder>/<HBJSON name>``.
            输出文件夹, 每个模型要用不同的文件夹. 结果在以 recipe 名称命名的子文件夹里.
            默认为 ``<simulation folder>/<HBJSON name>``.
        radiance_check: Check the version of Radiance first.
            是否先检查 Radiance 的版本.
        silent: Hide the log messages. The progress bar stays.
            是否隐藏日志, 进度条仍然显示.
        leave: Whether the finished progress bar stays. ``None`` removes it only if
            it is inside another progress bar.
            完成后是否保留进度条. ``None`` 表示只有嵌套在另一个进度条里时才移除.

    Returns:
        Paths and result file metadata for the recipe run.
        各结果文件夹和结果文件的路径.
    """
    hbjson_path = Path(hbjson_file)
    if not hbjson_path.is_file() or hbjson_path.suffix.lower() != ".hbjson":
        raise FileNotFoundError(
            f"HBJSON file '{hbjson_file}' does not exist or is not a valid HBJSON file."
        )

    recipe = Recipe("point-in-time-grid")
    recipe.input_value_by_name(
        "model",
        str(hbjson_path),
    )
    recipe.input_value_by_name(
        "sky",
        sky,
    )
    recipe.input_value_by_name(
        "metric",
        metric,
    )
    recipe.input_value_by_name(
        "grid-filter",
        grid_filter,
    )
    recipe.input_value_by_name(
        "radiance-parameters",
        radiance_parameters,
    )

    project_folder = _run_recipe(
        recipe,
        settings,
        folder=folder,
        radiance_check=radiance_check,
        silent=silent,
        leave=leave,
    )
    simulation_folder = _simulation_folder(
        recipe,
        project_folder,
    )

    results_folders = [
        simulation_folder / "results" / "pit",
    ]
    grids_info = [
        results_folder / "grids_info.json"
        for results_folder in results_folders
    ]
    result_files: Dict[str, Path] = {}
    for results_folder in results_folders:
        result_files.update(_res_files(results_folder))

    if len(result_files) == 0:
        raise RuntimeError(
            f"No point-in-time result files were found in {simulation_folder}."
        )

    return {
        "project_folder": project_folder,
        "simulation_folder": simulation_folder,
        "results": results_folders,
        "grids_info": grids_info,
        "result_files": result_files,
    }


def run_daylight_factor(
    hbjson_file: Union[str, "PathLike[str]"],
    settings: Optional[RecipeSettings] = None,
    grid_filter: str = "*",
    radiance_parameters: str = DEFAULT_DAYLIGHT_FACTOR_RADIANCE_PARAMETERS,
    *,
    folder: Optional[Union[str, "PathLike[str]"]] = None,
    radiance_check: bool = True,
    silent: bool = False,
    leave: Optional[bool] = None,
) -> "DaylightFactorResult":
    """Run a daylight factor study from a Honeybee model.

    用 Honeybee 模型计算采光系数.

    Args:
        hbjson_file: Honeybee model file with sensor grids.
            带传感器网格的 Honeybee 模型文件.
        settings: lbt-recipes run settings.
            lbt-recipes 的运行设置.
        grid_filter: Sensor grid identifier or pattern.
            传感器网格的标识或匹配模式, ``*`` 表示全部.
        radiance_parameters: Radiance command parameters.
            Radiance 参数.
        folder: Output folder, a different one for each model. The results are in
            its subfolder with the name of the recipe. Defaults to
            ``<simulation folder>/<HBJSON name>``.
            输出文件夹, 每个模型要用不同的文件夹. 结果在以 recipe 名称命名的子文件夹里.
            默认为 ``<simulation folder>/<HBJSON name>``.
        radiance_check: Check the version of Radiance first.
            是否先检查 Radiance 的版本.
        silent: Hide the log messages. The progress bar stays.
            是否隐藏日志, 进度条仍然显示.
        leave: Whether the finished progress bar stays. ``None`` removes it only if
            it is inside another progress bar.
            完成后是否保留进度条. ``None`` 表示只有嵌套在另一个进度条里时才移除.

    Returns:
        Project folder, simulation folder, and daylight factor result folder.
        项目文件夹, 模拟文件夹和采光系数结果文件夹.
    """
    hbjson_path = Path(hbjson_file)
    if not hbjson_path.is_file() or hbjson_path.suffix.lower() != ".hbjson":
        raise FileNotFoundError(
            f"HBJSON file '{hbjson_file}' does not exist or is not a valid HBJSON file."
        )

    recipe = Recipe("daylight-factor")
    recipe.input_value_by_name(
        "model",
        str(hbjson_path),
    )
    recipe.input_value_by_name(
        "grid-filter",
        grid_filter,
    )
    recipe.input_value_by_name(
        "radiance-parameters",
        radiance_parameters,
    )

    project_folder = _run_recipe(
        recipe,
        settings,
        folder=folder,
        radiance_check=radiance_check,
        silent=silent,
        leave=leave,
    )

    simulation_folder = _simulation_folder(
        recipe,
        project_folder,
    )
    return {
        "project_folder": project_folder,
        "simulation_folder": simulation_folder,
        "results": simulation_folder / "results",
    }


def run_annual_irradiance(
    hbjson_file: Union[str, "PathLike[str]"],
    weather: "WeatherInput",
    settings: Optional[RecipeSettings] = None,
    timestep: int = 1,
    output_type: "IrradianceOutputType" = "solar",
    north: float = 0.0,
    grid_filter: str = "*",
    radiance_parameters: str = DEFAULT_ANNUAL_IRRADIANCE_RADIANCE_PARAMETERS,
    *,
    folder: Optional[Union[str, "PathLike[str]"]] = None,
    radiance_check: bool = True,
    silent: bool = False,
    leave: Optional[bool] = None,
) -> "AnnualIrradianceResult":
    """Run annual irradiance simulation from a Honeybee model and weather data.

    用 Honeybee 模型和天气数据运行全年辐照度模拟.

    Args:
        hbjson_file: Honeybee model file with sensor grids.
            带传感器网格的 Honeybee 模型文件.
        weather: Ladybug Wea object, WEA file, or EPW file.
            Ladybug 的 Wea 对象, WEA 文件或 EPW 文件.
        settings: lbt-recipes run settings.
            lbt-recipes 的运行设置.
        timestep: Number of timesteps per hour of the weather data.
            天气数据每小时的时间步数.
        output_type: Irradiance output type, either ``solar`` or ``visible``.
            辐照度类型: ``solar`` 是全部太阳光谱, ``visible`` 只有可见光.
        north: North angle in degrees, counterclockwise from the Y-axis.
            北向角, 单位为度, 从 Y 轴逆时针计算.
        grid_filter: Sensor grid identifier or pattern.
            传感器网格的标识或匹配模式, ``*`` 表示全部.
        radiance_parameters: Radiance command parameters.
            Radiance 参数.
        folder: Output folder, a different one for each model. The results are in
            its subfolder with the name of the recipe. Defaults to
            ``<simulation folder>/<HBJSON name>``.
            输出文件夹, 每个模型要用不同的文件夹. 结果在以 recipe 名称命名的子文件夹里.
            默认为 ``<simulation folder>/<HBJSON name>``.
        radiance_check: Check the version of Radiance first.
            是否先检查 Radiance 的版本.
        silent: Hide the log messages. The progress bar stays.
            是否隐藏日志, 进度条仍然显示.
        leave: Whether the finished progress bar stays. ``None`` removes it only if
            it is inside another progress bar.
            完成后是否保留进度条. ``None`` 表示只有嵌套在另一个进度条里时才移除.

    Returns:
        Project folder, simulation folder, raw irradiance result folders,
        average irradiance folder, peak irradiance folder, and cumulative
        radiation folder.
        项目文件夹, 模拟文件夹, 原始辐照度文件夹, 以及平均辐照度,
        峰值辐照度和累计辐射量文件夹.
    """
    hbjson_path = Path(hbjson_file)
    if not hbjson_path.is_file() or hbjson_path.suffix.lower() != ".hbjson":
        raise FileNotFoundError(
            f"HBJSON file '{hbjson_file}' does not exist or is not a valid HBJSON file."
        )
    weather_value = _recipe_weather_value(weather)

    recipe = Recipe("annual-irradiance")
    recipe.input_value_by_name(
        "model",
        str(hbjson_path),
    )
    recipe.input_value_by_name(
        "wea",
        weather_value,
    )
    recipe.input_value_by_name(
        "timestep",
        timestep,
    )
    recipe.input_value_by_name(
        "output-type",
        output_type,
    )
    recipe.input_value_by_name(
        "north",
        north,
    )
    recipe.input_value_by_name(
        "grid-filter",
        grid_filter,
    )
    recipe.input_value_by_name(
        "radiance-parameters",
        radiance_parameters,
    )

    project_folder = _run_recipe(
        recipe,
        settings,
        folder=folder,
        radiance_check=radiance_check,
        silent=silent,
        leave=leave,
    )

    simulation_folder = _simulation_folder(
        recipe,
        project_folder,
    )
    return {
        "project_folder": project_folder,
        "simulation_folder": simulation_folder,
        "results": simulation_folder / "results" / "total",
        "results_direct": simulation_folder / "results" / "direct",
        "average_irradiance": simulation_folder / "metrics" / "average_irradiance",
        "peak_irradiance": simulation_folder / "metrics" / "peak_irradiance",
        "cumulative_radiation": (
            simulation_folder / "metrics" / "cumulative_radiation"
        ),
    }


def run_cumulative_radiation(
    hbjson_file: Union[str, "PathLike[str]"],
    weather: "WeatherInput",
    settings: Optional[RecipeSettings] = None,
    timestep: int = 1,
    sky_density: int = 1,
    north: float = 0.0,
    grid_filter: str = "*",
    radiance_parameters: str = DEFAULT_CUMULATIVE_RADIATION_RADIANCE_PARAMETERS,
    *,
    folder: Optional[Union[str, "PathLike[str]"]] = None,
    radiance_check: bool = True,
    silent: bool = False,
    leave: Optional[bool] = None,
) -> "CumulativeRadiationResult":
    """Run cumulative radiation simulation from a Honeybee model and weather data.

    用 Honeybee 模型和天气数据计算累计辐射量.

    Args:
        hbjson_file: Honeybee model file with sensor grids.
            带传感器网格的 Honeybee 模型文件.
        weather: Ladybug Wea object, WEA file, or EPW file.
            Ladybug 的 Wea 对象, WEA 文件或 EPW 文件.
        settings: lbt-recipes run settings.
            lbt-recipes 的运行设置.
        timestep: Number of timesteps per hour of the weather data.
            天气数据每小时的时间步数.
        sky_density: Tregenza sky subdivision density. 1 divides the sky into 145 parts,
            a higher value into more.
            天空划分密度. 1 把天空分成 145 块, 数值越大分得越细.
        north: North angle in degrees, counterclockwise from the Y-axis.
            北向角, 单位为度, 从 Y 轴逆时针计算.
        grid_filter: Sensor grid identifier or pattern.
            传感器网格的标识或匹配模式, ``*`` 表示全部.
        radiance_parameters: Radiance command parameters.
            Radiance 参数.
        folder: Output folder, a different one for each model. The results are in
            its subfolder with the name of the recipe. Defaults to
            ``<simulation folder>/<HBJSON name>``.
            输出文件夹, 每个模型要用不同的文件夹. 结果在以 recipe 名称命名的子文件夹里.
            默认为 ``<simulation folder>/<HBJSON name>``.
        radiance_check: Check the version of Radiance first.
            是否先检查 Radiance 的版本.
        silent: Hide the log messages. The progress bar stays.
            是否隐藏日志, 进度条仍然显示.
        leave: Whether the finished progress bar stays. ``None`` removes it only if
            it is inside another progress bar.
            完成后是否保留进度条. ``None`` 表示只有嵌套在另一个进度条里时才移除.

    Returns:
        Project folder, simulation folder, average irradiance folder, and
        cumulative radiation folder.
        项目文件夹, 模拟文件夹, 平均辐照度文件夹和累计辐射量文件夹.
    """
    hbjson_path = Path(hbjson_file)
    if not hbjson_path.is_file() or hbjson_path.suffix.lower() != ".hbjson":
        raise FileNotFoundError(
            f"HBJSON file '{hbjson_file}' does not exist or is not a valid HBJSON file."
        )
    weather_value = _recipe_weather_value(weather)

    recipe = Recipe("cumulative-radiation")
    recipe.input_value_by_name(
        "model",
        str(hbjson_path),
    )
    recipe.input_value_by_name(
        "wea",
        weather_value,
    )
    recipe.input_value_by_name(
        "timestep",
        timestep,
    )
    recipe.input_value_by_name(
        "sky-density",
        sky_density,
    )
    recipe.input_value_by_name(
        "north",
        north,
    )
    recipe.input_value_by_name(
        "grid-filter",
        grid_filter,
    )
    recipe.input_value_by_name(
        "radiance-parameters",
        radiance_parameters,
    )

    project_folder = _run_recipe(
        recipe,
        settings,
        folder=folder,
        radiance_check=radiance_check,
        silent=silent,
        leave=leave,
    )

    simulation_folder = _simulation_folder(
        recipe,
        project_folder,
    )
    return {
        "project_folder": project_folder,
        "simulation_folder": simulation_folder,
        "average_irradiance": simulation_folder / "results" / "average_irradiance",
        "cumulative_radiation": (
            simulation_folder / "results" / "cumulative_radiation"
        ),
    }


def run_direct_sun_hours(
    hbjson_file: Union[str, "PathLike[str]"],
    weather: "WeatherInput",
    settings: Optional[RecipeSettings] = None,
    timestep: int = 1,
    north: float = 0.0,
    grid_filter: str = "*",
    *,
    folder: Optional[Union[str, "PathLike[str]"]] = None,
    radiance_check: bool = True,
    silent: bool = False,
    leave: Optional[bool] = None,
) -> "DirectSunHoursResult":
    """Run direct sun hours simulation from a Honeybee model and weather data.

    用 Honeybee 模型和天气数据计算直射日照小时数.

    Args:
        hbjson_file: Honeybee model file with sensor grids.
            带传感器网格的 Honeybee 模型文件.
        weather: Ladybug Wea object, WEA file, or EPW file.
            Ladybug 的 Wea 对象, WEA 文件或 EPW 文件.
        settings: lbt-recipes run settings.
            lbt-recipes 的运行设置.
        timestep: Number of timesteps per hour of the weather data.
            天气数据每小时的时间步数.
        north: North angle in degrees, counterclockwise from the Y-axis.
            北向角, 单位为度, 从 Y 轴逆时针计算.
        grid_filter: Sensor grid identifier or pattern.
            传感器网格的标识或匹配模式, ``*`` 表示全部.
        folder: Output folder, a different one for each model. The results are in
            its subfolder with the name of the recipe. Defaults to
            ``<simulation folder>/<HBJSON name>``.
            输出文件夹, 每个模型要用不同的文件夹. 结果在以 recipe 名称命名的子文件夹里.
            默认为 ``<simulation folder>/<HBJSON name>``.
        radiance_check: Check the version of Radiance first.
            是否先检查 Radiance 的版本.
        silent: Hide the log messages. The progress bar stays.
            是否隐藏日志, 进度条仍然显示.
        leave: Whether the finished progress bar stays. ``None`` removes it only if
            it is inside another progress bar.
            完成后是否保留进度条. ``None`` 表示只有嵌套在另一个进度条里时才移除.

    Returns:
        Project folder, simulation folder, direct sun-hours result folder,
        and cumulative sun-hours result folder.
        项目文件夹, 模拟文件夹, 逐时直射日照文件夹和累计日照小时数文件夹.
    """
    hbjson_path = Path(hbjson_file)
    if not hbjson_path.is_file() or hbjson_path.suffix.lower() != ".hbjson":
        raise FileNotFoundError(
            f"HBJSON file '{hbjson_file}' does not exist or is not a valid HBJSON file."
        )
    weather_value = _recipe_weather_value(weather)

    recipe = Recipe("direct-sun-hours")
    recipe.input_value_by_name(
        "model",
        str(hbjson_path),
    )
    recipe.input_value_by_name(
        "wea",
        weather_value,
    )
    recipe.input_value_by_name(
        "timestep",
        timestep,
    )
    recipe.input_value_by_name(
        "north",
        north,
    )
    recipe.input_value_by_name(
        "grid-filter",
        grid_filter,
    )

    project_folder = _run_recipe(
        recipe,
        settings,
        folder=folder,
        radiance_check=radiance_check,
        silent=silent,
        leave=leave,
    )

    simulation_folder = _simulation_folder(
        recipe,
        project_folder,
    )
    return {
        "project_folder": project_folder,
        "simulation_folder": simulation_folder,
        "direct_sun_hours": simulation_folder / "results" / "direct_sun_hours",
        "cumulative_sun_hours": simulation_folder / "results" / "cumulative",
    }
