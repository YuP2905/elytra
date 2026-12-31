from __future__ import annotations

import ast
from collections import Counter
import logging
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
        WeaInput,
    )

from honeybee_radiance.config import folders as radiance_folders
from ladybug.wea import Wea
from lbt_recipes.recipe import Recipe
from lbt_recipes.settings import RecipeSettings
from lbt_recipes.version import check_radiance_date
from tqdm import tqdm

from ...core.config import recipe_environment
from ...core.engine import run_engine
from ..config import (
    DEFAULT_ANNUAL_DAYLIGHT_RADIANCE_PARAMETERS,
    DEFAULT_ANNUAL_DAYLIGHT_THRESHOLDS,
    DEFAULT_ANNUAL_IRRADIANCE_RADIANCE_PARAMETERS,
    DEFAULT_CUMULATIVE_RADIATION_RADIANCE_PARAMETERS,
    DEFAULT_DAYLIGHT_FACTOR_RADIANCE_PARAMETERS,
    DEFAULT_POINT_IN_TIME_GRID_RADIANCE_PARAMETERS,
)

# Upstream prefers the queenbee of the Ladybug Tools installation, which runs the
# recipes with other package versions than this environment.
_QUEENBEE_PATH = which(os.path.join(get_path("scripts"), "queenbee"))


_STEP = re.compile(r"(Started|\.\.\.finished) running (\w+)")


def _step_count(
    recipe_folder: Path,
) -> int:
    """Count the steps of a recipe before it runs.

    Args:
        recipe_folder: Folder with the Python files of the recipe.

    Returns:
        Number of steps that run a program. The others only contain such steps.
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

    Args:
        None.

    Returns:
        Function that updates a progress bar for a line that a recipe prints. It
        returns the level and the text of the message for the log.
    """
    started: "Counter[str]" = Counter()
    finished: "Counter[str]" = Counter()

    def read_line(bar: "tqdm[NoReturn]", line: str) -> Tuple[int, str]:
        # Most lines start with the date, the time, and INFO.
        text = line.split(" INFO: ", 1)[-1]
        step = _STEP.match(text)
        if step is None:
            return logging.DEBUG, text
        (started if step[1] == "Started" else finished)[step[2]] += 1

        done = round(sum(finished[name] / started[name] for name in started), 1)
        # Another part can start after the first ones finish, so never go back.
        bar.n = max(bar.n, int(done) if done.is_integer() else done)
        running = ", ".join(
            name if started[name] == 1 else f"{name} {finished[name]}/{started[name]}"
            for name in started
            if finished[name] < started[name]
        )
        # The name, the numbers, and a short bar need 60 characters.
        width = cast(Optional[int], bar.format_dict["ncols"]) or 120
        space = max(width - 60, 3)
        if len(running) > space:
            running = f"{running[:space - 3]}..."
        bar.set_postfix_str(running, refresh=False)
        return logging.INFO, text

    return read_line


def _recipe_output_path(
    recipe: Recipe,
    output_name: str,
    project_folder: Path,
) -> Path:
    """Return an output path from an lbt-recipes recipe run.

    Args:
        recipe: Completed lbt-recipes recipe.
        output_name: Recipe output name.
        project_folder: Recipe project folder.

    Returns:
        Output path resolved by the recipe.
    """
    return Path(
        cast(
            str,
            recipe.output_value_by_name(
                output_name,
                str(project_folder),
            )
        )
    )


def _npy_files(
    folder: Path,
) -> List[Path]:
    """Return sorted ``.npy`` files from a result folder.

    Args:
        folder: Result folder to search.

    Returns:
        Sorted ``.npy`` file paths.
    """
    return sorted(folder.glob("*.npy"))


def _res_files(
    folder: Path,
) -> Dict[str, Path]:
    """Return Radiance ``.res`` files keyed by file stem.

    Args:
        folder: Result folder to search.

    Returns:
        ``.res`` file paths keyed by file stem.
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

    This does the same as ``Recipe.run``, which cannot show a progress bar.

    Args:
        recipe: Recipe with all required input values assigned.
        settings: lbt-recipes run settings.
        folder: Recipe project folder. It has priority over the one in the settings.
        radiance_check: Run Radiance dependency checks.
        silent: Hide the log messages. The progress bar stays.
        leave: Whether the finished progress bar stays.

    Returns:
        Recipe project folder.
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
    if simulation_folder.is_dir() and not settings.reload_old:
        rmtree(simulation_folder)
    project_folder.mkdir(parents=True, exist_ok=True)
    inputs_file = recipe.write_inputs_json(
        str(project_folder),
        cpu_count=workers,
    )

    failure = run_engine(
        name,
        [
            _QUEENBEE_PATH,
            "local",
            "run",
            recipe.path,
            str(project_folder),
            "-i",
            inputs_file,
            "--workers",
            str(workers),
            "--env",
            f"PATH={radiance_folders.radbin_path}",
            "--env",
            f"RAYPATH={radiance_folders.radlib_path}",
            "--name",
            simulation_folder.name,
            *(
                ["--debug", settings.debug_folder]
                if settings.debug_folder is not None
                else []
            ),
        ],
        project_folder,
        None,
        _recipe_progress(),
        total=_step_count(Path(cast(str, recipe.path))),
        # The exit code is 0 even if a step fails.
        success_text="This progress looks :)",
        environment=recipe_environment(),
        silent=silent,
        leave=leave,
    )
    if failure is not None:
        raise RuntimeError(
            f"Radiance recipe '{name}' failed in '{project_folder}':\n{failure}"
        )
    return project_folder


def _simulation_folder(
    recipe: Recipe,
    project_folder: Path,
) -> Path:
    """Return the simulation folder from a completed recipe.

    Args:
        recipe: Completed recipe.
        project_folder: Recipe project folder.

    Returns:
        Simulation folder path.
    """
    simulation_id = cast(Optional[str], recipe.simulation_id)
    if simulation_id is None:
        raise RuntimeError(
            "Radiance recipe did not return a simulation id."
        )
    return project_folder / simulation_id


def _recipe_wea_value(
    wea: "WeaInput",
) -> Union[str, Wea]:
    """Return a WEA recipe input value from a Wea object or weather file.

    Args:
        wea: Ladybug Wea object, WEA file, or EPW file.

    Returns:
        Wea object or validated weather file path string.
    """
    if isinstance(wea, Wea):
        return wea

    wea_path = Path(wea)
    if not wea_path.is_file() or wea_path.suffix.lower() not in {".wea", ".epw"}:
        raise FileNotFoundError(
            f"WEA input '{wea}' does not exist or is not a valid WEA/EPW file."
        )
    return str(wea_path)


def _annual_groups(
    results_folder: Path,
) -> Dict[str, "AnnualGroupResult"]:
    """Find annual daylight aperture group result folders.

    Args:
        results_folder: Annual daylight recipe results folder.

    Returns:
        Aperture group metadata keyed by ``light_path/identifier``.
    """
    aperture_groups: Dict[str, "AnnualGroupResult"] = {}
    for total_dir in sorted(results_folder.glob("*/*/total")):
        if not total_dir.is_dir():
            continue

        group_folder = total_dir.parent
        direct_dir = group_folder / "direct"
        if not direct_dir.is_dir():
            continue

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
            "direct_npy": _npy_files(direct_dir),
        }

    if len(aperture_groups) == 0:
        raise RuntimeError(
            f"No annual daylight aperture group results were found in {results_folder}."
        )

    return aperture_groups


def run_annual(
    hbjson_file: Union[str, "PathLike[str]"],
    wea: "WeaInput",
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
    """Run annual daylight grid simulation from a Honeybee model and WEA.

    Args:
        hbjson_file: Honeybee model file.
        wea: Ladybug Wea object, WEA file, or EPW file.
        settings: lbt-recipes run settings.
        north: North angle in degrees.
        thresholds: Annual daylight threshold string.
        schedule: Occupancy schedule input accepted by lbt-recipes.
        grid_filter: Sensor grid filter.
        radiance_parameters: Radiance command parameters.
        enhanced: Use the enhanced annual daylight recipe.
        folder: Output folder. The results are in its subfolder with the name of
            the recipe. Defaults to ``<simulation folder>/<HBJSON name>``.
        radiance_check: Run Radiance dependency checks.
        silent: Hide the log messages. The progress bar stays.
        leave: Whether the finished progress bar stays. ``None`` removes it only if
            it is inside another progress bar.

    Returns:
        Paths and aperture group metadata for the recipe run.
    """
    hbjson_path = Path(hbjson_file)
    if not hbjson_path.is_file() or hbjson_path.suffix.lower() != ".hbjson":
        raise FileNotFoundError(
            f"HBJSON file '{hbjson_file}' does not exist or is not a valid HBJSON file."
        )
    wea_value = _recipe_wea_value(wea)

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
        wea_value,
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

    try:
        results_folder = _recipe_output_path(
            recipe,
            "results",
            project_folder,
        )
        metrics_folder = _recipe_output_path(
            recipe,
            "metrics",
            project_folder,
        )
        return {
            "project_folder": project_folder,
            "simulation_folder": simulation_folder,
            "results": results_folder,
            "metrics": metrics_folder,
            "aperture_groups": _annual_groups(results_folder),
        }
    except Exception as e:
        raise RuntimeError(
            recipe.failure_message(str(project_folder))
        ) from e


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

    Args:
        hbjson_file: Honeybee model file.
        sky: Honeybee Radiance sky input.
        settings: lbt-recipes run settings.
        metric: Point-in-time metric.
        grid_filter: Sensor grid filter.
        radiance_parameters: Radiance command parameters.
        folder: Output folder. The results are in its subfolder with the name of
            the recipe. Defaults to ``<simulation folder>/<HBJSON name>``.
        radiance_check: Run Radiance dependency checks.
        silent: Hide the log messages. The progress bar stays.
        leave: Whether the finished progress bar stays. ``None`` removes it only if
            it is inside another progress bar.

    Returns:
        Paths and result file metadata for the recipe run.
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

    try:
        results_folders = [
            simulation_folder / "results" / "pit",
        ]
        grids_info = [
            results_folder / "grids_info.json"
            for results_folder in results_folders
        ]
        result_files: Dict[str, Path] = {}
        for results_folder in results_folders:
            results_folder = cast(Path, results_folder)
            result_files.update(_res_files(results_folder))

        if len(result_files) == 0:
            raise RuntimeError(
                "No point-in-time result files were found."
            )

        return {
            "project_folder": project_folder,
            "simulation_folder": simulation_folder,
            "results": results_folders,
            "grids_info": grids_info,
            "result_files": result_files,
        }
    except Exception as e:
        raise RuntimeError(
            recipe.failure_message(str(project_folder))
        ) from e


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

    Args:
        hbjson_file: Honeybee model file with sensor grids.
        settings: lbt-recipes run settings.
        grid_filter: Sensor grid identifier or pattern.
        radiance_parameters: Radiance command parameters.
        folder: Output folder. The results are in its subfolder with the name of
            the recipe. Defaults to ``<simulation folder>/<HBJSON name>``.
        radiance_check: Run Radiance dependency checks.
        silent: Hide the log messages. The progress bar stays.
        leave: Whether the finished progress bar stays. ``None`` removes it only if
            it is inside another progress bar.

    Returns:
        Project folder, simulation folder, and daylight factor result folder.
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

    try:
        return {
            "project_folder": project_folder,
            "simulation_folder": _simulation_folder(
                recipe,
                project_folder,
            ),
            "results": _recipe_output_path(
                recipe,
                "results",
                project_folder,
            ),
        }
    except Exception as e:
        raise RuntimeError(
            recipe.failure_message(str(project_folder))
        ) from e


def run_annual_irradiance(
    hbjson_file: Union[str, "PathLike[str]"],
    wea: "WeaInput",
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
    """Run annual irradiance simulation from a Honeybee model and WEA.

    Args:
        hbjson_file: Honeybee model file with sensor grids.
        wea: Ladybug Wea object, WEA file, or EPW file.
        settings: lbt-recipes run settings.
        timestep: Timestep of the input WEA.
        output_type: Irradiance output type, either ``solar`` or ``visible``.
        north: North angle in degrees.
        grid_filter: Sensor grid identifier or pattern.
        radiance_parameters: Radiance command parameters.
        folder: Output folder. The results are in its subfolder with the name of
            the recipe. Defaults to ``<simulation folder>/<HBJSON name>``.
        radiance_check: Run Radiance dependency checks.
        silent: Hide the log messages. The progress bar stays.
        leave: Whether the finished progress bar stays. ``None`` removes it only if
            it is inside another progress bar.

    Returns:
        Project folder, simulation folder, raw irradiance result folders,
        average irradiance folder, peak irradiance folder, and cumulative
        radiation folder.
    """
    hbjson_path = Path(hbjson_file)
    if not hbjson_path.is_file() or hbjson_path.suffix.lower() != ".hbjson":
        raise FileNotFoundError(
            f"HBJSON file '{hbjson_file}' does not exist or is not a valid HBJSON file."
        )
    wea_value = _recipe_wea_value(wea)

    recipe = Recipe("annual-irradiance")
    recipe.input_value_by_name(
        "model",
        str(hbjson_path),
    )
    recipe.input_value_by_name(
        "wea",
        wea_value,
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

    try:
        return {
            "project_folder": project_folder,
            "simulation_folder": _simulation_folder(
                recipe,
                project_folder,
            ),
            "results": _recipe_output_path(
                recipe,
                "results",
                project_folder,
            ),
            "results_direct": _recipe_output_path(
                recipe,
                "results-direct",
                project_folder,
            ),
            "average_irradiance": _recipe_output_path(
                recipe,
                "average-irradiance",
                project_folder,
            ),
            "peak_irradiance": _recipe_output_path(
                recipe,
                "peak-irradiance",
                project_folder,
            ),
            "cumulative_radiation": _recipe_output_path(
                recipe,
                "cumulative-radiation",
                project_folder,
            ),
        }
    except Exception as e:
        raise RuntimeError(
            recipe.failure_message(str(project_folder))
        ) from e


def run_cumulative_radiation(
    hbjson_file: Union[str, "PathLike[str]"],
    wea: "WeaInput",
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
    """Run cumulative radiation simulation from a Honeybee model and WEA.

    Args:
        hbjson_file: Honeybee model file with sensor grids.
        wea: Ladybug Wea object, WEA file, or EPW file.
        settings: lbt-recipes run settings.
        timestep: Timestep of the input WEA.
        sky_density: Tregenza sky subdivision density.
        north: North angle in degrees.
        grid_filter: Sensor grid identifier or pattern.
        radiance_parameters: Radiance command parameters.
        folder: Output folder. The results are in its subfolder with the name of
            the recipe. Defaults to ``<simulation folder>/<HBJSON name>``.
        radiance_check: Run Radiance dependency checks.
        silent: Hide the log messages. The progress bar stays.
        leave: Whether the finished progress bar stays. ``None`` removes it only if
            it is inside another progress bar.

    Returns:
        Project folder, simulation folder, average irradiance folder, and
        cumulative radiation folder.
    """
    hbjson_path = Path(hbjson_file)
    if not hbjson_path.is_file() or hbjson_path.suffix.lower() != ".hbjson":
        raise FileNotFoundError(
            f"HBJSON file '{hbjson_file}' does not exist or is not a valid HBJSON file."
        )
    wea_value = _recipe_wea_value(wea)

    recipe = Recipe("cumulative-radiation")
    recipe.input_value_by_name(
        "model",
        str(hbjson_path),
    )
    recipe.input_value_by_name(
        "wea",
        wea_value,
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

    try:
        return {
            "project_folder": project_folder,
            "simulation_folder": _simulation_folder(
                recipe,
                project_folder,
            ),
            "average_irradiance": _recipe_output_path(
                recipe,
                "average-irradiance",
                project_folder,
            ),
            "cumulative_radiation": _recipe_output_path(
                recipe,
                "cumulative-radiation",
                project_folder,
            ),
        }
    except Exception as e:
        raise RuntimeError(
            recipe.failure_message(str(project_folder))
        ) from e


def run_direct_sun_hours(
    hbjson_file: Union[str, "PathLike[str]"],
    wea: "WeaInput",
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
    """Run direct sun hours simulation from a Honeybee model and WEA.

    Args:
        hbjson_file: Honeybee model file with sensor grids.
        wea: Ladybug Wea object, WEA file, or EPW file.
        settings: lbt-recipes run settings.
        timestep: Timestep of the input WEA.
        north: North angle in degrees.
        grid_filter: Sensor grid identifier or pattern.
        folder: Output folder. The results are in its subfolder with the name of
            the recipe. Defaults to ``<simulation folder>/<HBJSON name>``.
        radiance_check: Run Radiance dependency checks.
        silent: Hide the log messages. The progress bar stays.
        leave: Whether the finished progress bar stays. ``None`` removes it only if
            it is inside another progress bar.

    Returns:
        Project folder, simulation folder, direct sun-hours result folder,
        and cumulative sun-hours result folder.
    """
    hbjson_path = Path(hbjson_file)
    if not hbjson_path.is_file() or hbjson_path.suffix.lower() != ".hbjson":
        raise FileNotFoundError(
            f"HBJSON file '{hbjson_file}' does not exist or is not a valid HBJSON file."
        )
    wea_value = _recipe_wea_value(wea)

    recipe = Recipe("direct-sun-hours")
    recipe.input_value_by_name(
        "model",
        str(hbjson_path),
    )
    recipe.input_value_by_name(
        "wea",
        wea_value,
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

    try:
        return {
            "project_folder": project_folder,
            "simulation_folder": _simulation_folder(
                recipe,
                project_folder,
            ),
            "direct_sun_hours": _recipe_output_path(
                recipe,
                "direct-sun-hours",
                project_folder,
            ),
            "cumulative_sun_hours": _recipe_output_path(
                recipe,
                "cumulative-sun-hours",
                project_folder,
            ),
        }
    except Exception as e:
        raise RuntimeError(
            recipe.failure_message(str(project_folder))
        ) from e
