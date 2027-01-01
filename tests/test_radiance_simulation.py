from __future__ import annotations

from contextlib import nullcontext
import json
import logging
import math
from pathlib import Path
import shutil
import socket
import tempfile
from typing import (
    Callable,
    Dict,
    List,
    Mapping,
    NoReturn,
    Optional,
    Tuple,
    cast,
)

from honeybee.config import folders as hb_folders
from honeybee.model import Model
from honeybee_radiance.properties.model import ModelRadianceProperties
from honeybee_radiance.sensorgrid import SensorGrid
from lbt_recipes.recipe import Recipe
from lbt_recipes.settings import RecipeSettings
import numpy as np
import pytest
from tqdm import tqdm

from elytra_component.honeybee.radiance import (
    annual_metrics,
    certain_illuminance,
    read_annual_metrics,
    read_annual_raw,
    read_res_folder,
    read_pit_results,
    recipe_settings,
    run_annual,
    run_annual_irradiance,
    run_cumulative_radiation,
    run_daylight_factor,
    run_direct_sun_hours,
    run_pit_grid,
    wea_from_epw,
)
from elytra_component.honeybee.radiance.simulation import run as radiance_run
from elytra_component.honeybee.radiance.typing import PitResult

# What stays of a run: the results, the metrics of them, and an overview.
RESULT_NAMES = {"results", "metrics", "grid_summary.csv"}


def _declared_outputs(
    recipe_name: str,
) -> Dict[str, str]:
    """Return the names and the paths of the outputs of an official recipe."""
    package = Path(Recipe(recipe_name).path) / "package.json"
    outputs = cast(
        Dict[str, List[Dict[str, Dict[str, str]]]],
        json.loads(package.read_text(encoding="utf-8")),
    )["outputs"]
    return {
        str(output["name"]).replace("-", "_"): output["from"]["path"]
        for output in outputs
    }


def test_wea_can_be_created_from_example_epw(
    example_epw: Path,
) -> None:
    wea = wea_from_epw(example_epw)

    assert len(wea.direct_normal_irradiance.values) == 8760
    assert len(wea.diffuse_horizontal_irradiance.values) == 8760


def test_recipe_uses_the_output_folder_and_counts_its_steps(
    tmp_path: Path,
    example_hbjson: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    simulation_folder = tmp_path / "point_in_time_grid"
    old_result = simulation_folder / "old.res"
    other_result = tmp_path / "run" / "eplusout.sql"
    for file in (old_result, other_result):
        file.parent.mkdir()
        file.touch()
    progress: List[Tuple[float, Optional[str]]] = []

    def fake_run_engine(
        _name: str,
        _command: List[str],
        folder: Path,
        _unit: Optional[str],
        read_line: Callable[["tqdm[NoReturn]", str], Tuple[int, str]],
        *,
        total: int,
        **_options: object,
    ) -> None:
        assert folder == simulation_folder
        assert not old_result.exists()

        with tqdm(total=total, disable=True) as bar:
            for text in (
                "Started running GenerateSky...",
                "...finished running GenerateSky in 0:00:01",
                "Started running RayTracing...",
                "Started running RayTracing...",
                "...finished running RayTracing in 0:00:01",
                "Started running RayTracing...",
            ):
                line = f"2027-01-01 12:30:05 INFO: {text}"
                assert read_line(bar, line) == (logging.INFO, text)
                progress.append((bar.n, cast(Optional[str], bar.postfix)))
            detail = "2027-01-01 12:30:05 INFO: [2/4] completed. 2 running."
            assert read_line(bar, detail) == (
                logging.DEBUG,
                "[2/4] completed. 2 running.",
            )
        # The steps are known before the recipe runs.
        assert total == 8

        result_folder = simulation_folder / "results" / "pit"
        result_folder.mkdir(parents=True)
        (result_folder / "test_grid.res").touch()

    monkeypatch.setattr(radiance_run, "run_engine", fake_run_engine)
    result = run_pit_grid(
        example_hbjson,
        certain_illuminance(),
        recipe_settings(folder=tmp_path / "settings"),
        folder=tmp_path,
        radiance_check=False,
    )

    assert result["simulation_folder"] == simulation_folder
    assert progress == [
        (0, "GenerateSky"),
        (1, ""),
        (1, "RayTracing"),
        (1, "RayTracing 0/2"),
        (1.5, "RayTracing 1/2"),
        # Another part starts, but the bar does not go back.
        (1.5, "RayTracing 1/3"),
    ]
    assert other_result.is_file()


@pytest.mark.parametrize(
    "run",
    [
        run_daylight_factor,
        run_annual_irradiance,
        run_cumulative_radiation,
        run_direct_sun_hours,
    ],
)
def test_results_are_the_output_folders_of_the_recipe(
    run: Callable[..., Mapping[str, Path]],
    tmp_path: Path,
    example_hbjson: Path,
    example_epw: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    def fake_run_engine(*_arguments: object, **_options: object) -> None:
        return

    monkeypatch.setattr(radiance_run, "run_engine", fake_run_engine)
    weather = [] if run is run_daylight_factor else [example_epw]
    result = dict(
        run(example_hbjson, *weather, folder=tmp_path, radiance_check=False)
    )

    assert result.pop("project_folder") == tmp_path
    simulation_folder = result.pop("simulation_folder")
    folders = _declared_outputs(simulation_folder.name)
    assert result == {name: simulation_folder / folders[name] for name in result}


@pytest.mark.parametrize(
    "recipe_name",
    [
        "annual-daylight",
        "annual-daylight-enhanced",
        "annual-irradiance",
        "cumulative-radiation",
        "daylight-factor",
        "direct-sun-hours",
        "point-in-time-grid",
    ],
)
def test_everything_that_a_recipe_declares_stays(recipe_name: str) -> None:
    paths = _declared_outputs(recipe_name).values()

    assert {path.split("/")[0] for path in paths} <= RESULT_NAMES


@pytest.mark.parametrize(
    ("settings", "failure", "is_cleaned"),
    [
        (recipe_settings(), None, True),
        (recipe_settings(), "A step failed.", False),
        (recipe_settings(reload_old=True), None, False),
        (recipe_settings(debug_folder=Path("steps")), None, True),
    ],
)
def test_files_of_the_steps_stay_only_if_somebody_needs_them(
    settings: RecipeSettings,
    failure: Optional[str],
    is_cleaned: bool,
    tmp_path: Path,
    example_hbjson: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    # A file of the user with the same name as the model.
    own_file = tmp_path / example_hbjson.name
    own_file.write_text("My own file")

    def fake_run_engine(
        _name: str,
        command: List[str],
        folder: Path,
        *_arguments: object,
        **_options: object,
    ) -> Optional[str]:
        if "--debug" in command:
            # The recipe runs in another folder, so the path has to be complete.
            debug_folder = Path(command[command.index("--debug") + 1])
            assert debug_folder == Path.cwd() / "steps"
        for name in ("results/pit/test_grid.res", "initial_results/a/b.res", "x.done"):
            (folder / name).parent.mkdir(parents=True, exist_ok=True)
            (folder / name).touch()
        return failure

    monkeypatch.setattr(radiance_run, "run_engine", fake_run_engine)
    with (
        nullcontext()
        if failure is None
        else pytest.raises(RuntimeError, match=failure)
    ):
        run_pit_grid(
            example_hbjson,
            certain_illuminance(),
            settings,
            folder=tmp_path,
            radiance_check=False,
        )

    names = {path.name for path in (tmp_path / "point_in_time_grid").iterdir()}
    all_names = {
        "results",
        "initial_results",
        "x.done",
        "point_in_time_grid_inputs.json",
        example_hbjson.name,
    }
    assert names == ({"results"} if is_cleaned else all_names)
    assert own_file.read_text() == "My own file"
    assert len(list(tmp_path.iterdir())) == 2


def test_models_in_a_loop_keep_their_own_results(
    tmp_path: Path,
    example_hbjson: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    def fake_run_engine(
        _name: str,
        _command: List[str],
        folder: Path,
        *_arguments: object,
        **_options: object,
    ) -> None:
        # The result tells which model was simulated.
        result_folder = folder / "results" / "pit"
        result_folder.mkdir(parents=True)
        for model_file in folder.glob("*.hbjson"):
            (result_folder / "test_grid.res").write_text(model_file.stem)

    simulation_folder = tmp_path / "simulation"
    monkeypatch.setattr(
        hb_folders, "_default_simulation_folder", str(simulation_folder)
    )
    monkeypatch.setattr(radiance_run, "run_engine", fake_run_engine)
    names = ("first", "second")
    results = [
        run_pit_grid(
            shutil.copy(example_hbjson, tmp_path / f"{name}.hbjson"),
            certain_illuminance(),
            radiance_check=False,
        )["result_files"]["test_grid"]
        for name in names
    ]

    assert results == [
        simulation_folder / name / "point_in_time_grid/results/pit/test_grid.res"
        for name in names
    ]
    assert tuple(result.read_text() for result in results) == names


def test_recipe_keeps_its_weather_and_schedule_in_its_own_folder(
    tmp_path: Path,
    example_hbjson: Path,
    example_epw: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    # All programs share the temp folder, so another recipe could change them there.
    temp_folder = tmp_path / "temp"
    temp_folder.mkdir()
    monkeypatch.setattr(tempfile, "tempdir", str(temp_folder))
    wea = wea_from_epw(example_epw)
    wea.location.city = "San Francisco \u65e7\u91d1\u5c71"

    def fake_run_engine(
        _name: str,
        command: List[str],
        folder: Path,
        *_arguments: object,
        **_options: object,
    ) -> None:
        assert folder == tmp_path / "annual_daylight_enhanced"
        inputs = cast(
            Dict[str, str],
            json.loads(Path(command[command.index("-i") + 1]).read_text()),
        )
        lines = (folder / inputs["wea"]).read_text().splitlines()
        assert lines[0].startswith("place San Francisco")
        assert lines[6:] == wea.to_file_string().splitlines()[6:]
        schedule = (folder / inputs["schedule"]).read_text().split()
        assert len(schedule) == 8760
        assert set(schedule) == {"0", "1"}
        (folder / "results/window/default/total").mkdir(parents=True)

    monkeypatch.setattr(radiance_run, "run_engine", fake_run_engine)
    run_annual(
        example_hbjson,
        wea,
        schedule="Generic Office Occupancy",
        folder=tmp_path,
        radiance_check=False,
    )

    assert not list(temp_folder.iterdir())


def test_annual_daylight_needs_hourly_weather(
    example_hbjson: Path,
    example_epw: Path,
) -> None:
    with pytest.raises(ValueError, match="one value per hour"):
        run_annual(example_hbjson, wea_from_epw(example_epw, timestep=2))


@pytest.mark.engine
@pytest.mark.slow
@pytest.mark.parametrize(
    "run",
    [
        run_daylight_factor,
        run_annual_irradiance,
        run_cumulative_radiation,
        run_direct_sun_hours,
    ],
)
def test_other_recipes_run_and_return_their_results(
    run: Callable[..., Mapping[str, Path]],
    tmp_path: Path,
    example_hbjson: Path,
    example_epw: Path,
    require_radiance: None,
) -> None:
    # Turned to the side, the window lets the low sun in as far as the sensor.
    arguments: Dict[str, object] = (
        {} if run is run_daylight_factor else {"weather": example_epw, "north": 90}
    )
    if run is not run_direct_sun_hours:
        # The lowest accuracy that still finds the window.
        arguments["radiance_parameters"] = "-ab 1 -ad 64 -lw 0.001"
    result = dict(run(example_hbjson, folder=tmp_path, **arguments))

    del result["project_folder"]
    simulation_folder = result.pop("simulation_folder")
    assert {path.name for path in simulation_folder.iterdir()} <= RESULT_NAMES
    for folder in result.values():
        hourly_values = folder / "test_grid.ill"
        if hourly_values.is_file():
            assert np.loadtxt(hourly_values).max() > 0.0
        else:
            assert read_res_folder(folder)["test_grid"].item() > 0.0


@pytest.mark.engine
@pytest.mark.slow
def test_pit_grid_simulation_runs_and_reads_results(
    tmp_path: Path,
    example_hbjson: Path,
    require_radiance: None,
    capfd: pytest.CaptureFixture[str],
) -> None:
    def run() -> PitResult:
        return run_pit_grid(
            example_hbjson,
            certain_illuminance(),
            recipe_settings(reload_old=True),
            folder=tmp_path / "radiance",
        )

    # Another recipe that starts at the same moment takes this port.
    with socket.socket() as port:
        port.bind(("0.0.0.0", 8082))
        result = run()

    out, err = capfd.readouterr()
    for step in range(9):
        assert f"{step}/8" in err
    assert "INFO:     point_in_time_grid: Started running CreateOctree...\n" in err
    assert out == ""
    assert "DEBUG:    point_in_time_grid: ===== Luigi Execution Summary" in err

    # The recipe itself writes this file. A step that starts no command has to run
    # there, because a new process for it costs more than the step.
    log_file = result["simulation_folder"] / "__logs__" / "logs.log"
    assert "running   LetPointInTimeGridFly" in log_file.read_text()

    assert result["simulation_folder"].is_dir()
    assert result["results"][0].is_dir()
    assert result["grids_info"][0].is_file()
    assert result["result_files"]["test_grid"].is_file()

    values = read_pit_results(result)
    folder_values = read_res_folder(result["results"][0])

    assert tuple(values) == ("test_grid",)
    assert tuple(folder_values) == ("test_grid",)
    assert values["test_grid"].shape == (1,)
    assert folder_values["test_grid"].shape == (1,)
    assert values["test_grid"].item() > 0.0

    # Nothing is left to do for a second run that reloads the first one.
    assert run() == result
    assert "Started running" not in capfd.readouterr().err
    assert read_pit_results(result)["test_grid"].item() == values["test_grid"].item()


@pytest.mark.engine
@pytest.mark.slow
def test_failed_recipe_raises_the_reason(
    tmp_path: Path,
    example_hbjson: Path,
    require_radiance: None,
) -> None:
    with pytest.raises(RuntimeError, match="All sensor grids were filtered out"):
        run_pit_grid(
            example_hbjson,
            certain_illuminance(),
            grid_filter="nothing",
            folder=tmp_path,
        )


@pytest.mark.engine
@pytest.mark.slow
@pytest.mark.parametrize("enhanced", [True, False])
def test_annual_daylight_simulation_reads_raw_and_metrics(
    enhanced: bool,
    tmp_path: Path,
    example_hbjson: Path,
    example_epw: Path,
    require_radiance: None,
) -> None:
    # The official standard recipe fails if the whole model has only one sensor.
    model = cast(Model, Model.from_hbjson(str(example_hbjson)))
    radiance = cast(ModelRadianceProperties, model.properties.radiance)
    grid = cast(SensorGrid, radiance.sensor_grids[0])
    radiance.add_sensor_grid(SensorGrid("second_grid", grid.sensors))
    model_file = tmp_path / "model.hbjson"
    model_file.write_text(json.dumps(model.to_dict()))

    wea = wea_from_epw(example_epw)
    result = run_annual(
        model_file,
        wea,
        # The lowest accuracy that still finds the window. This test checks the
        # steps and the reading, not the accuracy of Radiance.
        radiance_parameters="-ab 1 -ad 64 -lw 0.001",
        enhanced=enhanced,
        folder=tmp_path / "annual",
        silent=True,
    )

    raw_results = read_annual_raw(result)
    official_metrics = read_annual_metrics(result)
    custom_metrics = annual_metrics(
        result,
        "Always On",
    )

    group_id = "__static_apertures__/default"
    assert group_id in raw_results
    assert group_id in custom_metrics

    simulation_folder = result["simulation_folder"]
    assert {path.name for path in simulation_folder.iterdir()} == RESULT_NAMES

    total_values = raw_results[group_id]["total"]["test_grid"]
    assert total_values.shape[0] == 1
    assert total_values.shape[1] > 0
    assert total_values.max() > 0.0
    # Only the enhanced recipe returns the direct sunlight.
    direct_results = raw_results[group_id]["direct"]
    assert len(direct_results) == (2 if enhanced else 0)
    for direct_values in direct_results.values():
        assert direct_values.shape == total_values.shape

    assert set(official_metrics) == {
        "da",
        "cda",
        "udi",
        "udi_lower",
        "udi_upper",
    }

    grid_metrics = custom_metrics[group_id]["test_grid"]
    assert 0.0 <= grid_metrics["da"][0] <= 1.0
    assert 0.0 <= grid_metrics["cda"][0] <= 1.0
    assert 0.0 <= grid_metrics["udi"][0] <= 1.0
    for value in (*grid_metrics["ase_hours"], grid_metrics["ase"]):
        assert value >= 0.0 if enhanced else math.isnan(value)
