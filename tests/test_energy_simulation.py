from __future__ import annotations

from contextlib import nullcontext
import json
import logging
from pathlib import Path
import shutil
from typing import (
    Callable,
    Dict,
    List,
    NoReturn,
    Optional,
    Sequence,
    Tuple,
    cast,
)

import pytest
from ladybug.analysisperiod import AnalysisPeriod
from ladybug.datacollection import HourlyContinuousCollection
from tqdm import tqdm

from honeybee.config import folders as hb_folders
from honeybee.model import Model
from honeybee.room import Room
from honeybee_energy.config import folders as energy_folders
from honeybee_energy.hvac.heatcool.vrf import VRF
from honeybee_energy.lib.programtypes import program_type_by_identifier
from honeybee_energy.properties.room import RoomEnergyProperties
from honeybee_energy.result.match import match_faces_to_data
from honeybee_energy.shw import SHWSystem

from elytra_component.honeybee.energy import (
    load_energy_sql_comfort_results,
    load_energy_sql_faces_results,
    load_energy_sql_room_results,
    load_eui,
    load_measure,
    load_result_dictionary,
    run_energy_simulation,
    run_idf_simulation,
    run_osm_simulation,
    run_osw_simulation,
    simulation_output,
    simulation_parameter,
    sizing_parameter,
    write_hbjson_2_osm,
)
from elytra_component.honeybee.energy.simulation import run as energy_run
from elytra_component.honeybee.energy.typing import (
    ComfortResultName,
    EnergyResultName,
    FaceResultName,
)
from elytra_component.ladybug.io import weather_to_ddy

# One week, so that EnergyPlus needs less than a second.
WEEK = simulation_parameter(
    run_period=AnalysisPeriod(1, 1, 0, 1, 7, 23),
    timestep=1,
)


@pytest.mark.engine
def test_energy_simulation_writes_runs_and_reads_outputs(
    tmp_path: Path,
    example_hbjson: Path,
    example_epw: Path,
    require_openstudio: None,
    monkeypatch: pytest.MonkeyPatch,
    capfd: pytest.CaptureFixture[str],
) -> None:
    monkeypatch.chdir(tmp_path)
    simulation_files = write_hbjson_2_osm(
        example_hbjson,
        example_epw,
        "energy",
        WEEK,
    )

    assert simulation_files["osm"] == tmp_path / "energy" / "in.osm"
    assert simulation_files["idf"] == tmp_path / "energy" / "run" / "in.idf"

    result = run_energy_simulation(
        simulation_files,
        example_epw,
    )

    out, err = capfd.readouterr()
    assert "0/7" in err
    assert "7/7" in err
    assert "0/1 [" not in err
    assert "INFO:     EnergyPlus: Starting Simulation at 01/01/" in err
    assert "DEBUG:    EnergyPlus: Warming up" in err
    # Text that Ladybug Tools and the OpenStudio SDK print would break a progress
    # bar, so it is logged.
    assert out == ""
    assert "DEBUG:    Ladybug Tools: Updated end_day from 31 to 30" in err

    assert result["sql"].is_file()
    assert result["rdd"] is not None
    assert result["rdd"].is_file()
    # Nothing else stays. This model has no schedules that need a file.
    assert {path.name for path in (tmp_path / "energy").iterdir()} == {"in.osm", "run"}
    assert {path.name for path in (tmp_path / "energy" / "run").iterdir()} == {
        "in.idf",
        "eplusout.eio",
        "eplusout.err",
        "eplusout.mdd",
        "eplusout.rdd",
        "eplusout.sql",
        "eplustbl.htm",
    }

    eui = load_eui(result["sql"])
    output_names = load_result_dictionary(result["rdd"])

    assert eui["total_floor_area"] > 0.0
    assert eui["eui"] >= 0.0
    assert len(output_names) > 0


@pytest.mark.engine
def test_results_of_a_real_hvac_system_are_read(
    tmp_path: Path,
    example_hbjson: Path,
    example_epw: Path,
    require_openstudio: None,
) -> None:
    model = cast(Model, Model.from_hbjson(str(example_hbjson)))
    room = cast(Room, model.rooms[0])
    energy = cast(RoomEnergyProperties, room.properties.energy)
    energy.program_type = program_type_by_identifier(
        "2019::HighriseApartment::Apartment"
    )
    energy.hvac = VRF("Test VRF")
    energy.shw = SHWSystem("Test Heater", "Electric_WaterHeater")
    model_file = tmp_path / "model.hbjson"
    model_file.write_text(json.dumps(model.to_dict()))

    files = write_hbjson_2_osm(
        model_file,
        example_epw,
        tmp_path,
        simulation_parameter(
            output=simulation_output(
                zone_energy_use=True,
                system_energy_use=True,
                comfort_metrics=True,
                surface_temperature=True,
                surface_energy_flow=True,
            ),
            run_period=AnalysisPeriod(1, 1, 0, 1, 7, 23),
            timestep=1,
        ),
    )
    sql = run_energy_simulation(files, example_epw)["sql"]

    rooms = load_energy_sql_room_results(sql)
    summary = load_eui(sql)
    for name, end_use in (
        (EnergyResultName.HEATING, "Heating"),
        (EnergyResultName.COOLING, "Cooling"),
        (EnergyResultName.FAN_ELECTRIC, "Fans"),
        (EnergyResultName.HOT_WATER, "Water Systems"),
    ):
        energy_use = sum(
            cast(HourlyContinuousCollection, data).total
            for data in rooms[name]
        )
        expected = summary["end_uses"].get(end_use, 0) * summary["total_floor_area"]
        # EnergyPlus rounds the summary to 0.01 GJ, which is 2.8 kWh.
        assert energy_use == pytest.approx(expected, abs=2.8)

    faces = load_energy_sql_faces_results(sql)
    assert set(faces) == set(FaceResultName)
    for results in faces.values():
        # Six faces and one window.
        assert len(match_faces_to_data(results, room.faces)) == 7

    assert set(load_energy_sql_comfort_results(sql)) == set(ComfortResultName)


@pytest.mark.engine
def test_idf_osm_and_osw_files_can_run_on_their_own(
    tmp_path: Path,
    example_hbjson: Path,
    example_epw: Path,
    require_openstudio: None,
) -> None:
    files = write_hbjson_2_osm(
        example_hbjson,
        example_epw,
        tmp_path / "model",
        WEEK,
    )
    assert files["idf"] is not None
    model_files = {
        file: file.read_bytes()
        for file in (tmp_path / "model").rglob("*")
        if file.is_file()
    }

    idf_result = run_idf_simulation(
        files["idf"],
        example_epw,
        ["! An addition"],
        folder=tmp_path / "idf",
    )
    osm_result = run_osm_simulation(
        files["osm"],
        example_epw,
        folder=tmp_path / "osm",
    )

    assert idf_result["sql"] == tmp_path / "idf" / "eplusout.sql"
    assert osm_result["sql"] == tmp_path / "osm" / "run" / "eplusout.sql"
    assert {path.name for path in (tmp_path / "osm").iterdir()} == {
        "workflow.osw",
        "out.osw",
        "run",
    }
    # The files of the model stay as they were.
    assert model_files == {
        file: file.read_bytes()
        for file in (tmp_path / "model").rglob("*")
        if file.is_file()
    }

    osw_result = run_osw_simulation(
        tmp_path / "osm" / "workflow.osw",
        example_epw,
    )
    assert osw_result["sql"] == osm_result["sql"]


@pytest.mark.engine
def test_run_with_a_measure_shows_the_simulated_days(
    tmp_path: Path,
    example_hbjson: Path,
    example_epw: Path,
    require_openstudio: None,
    capfd: pytest.CaptureFixture[str],
) -> None:
    measures_folder = cast(str, energy_folders.lbt_measures_path)
    files = write_hbjson_2_osm(
        example_hbjson,
        example_epw,
        tmp_path,
        simulation_parameter(
            run_period=AnalysisPeriod(1, 1, 0, 2, 28, 23),
            timestep=1,
        ),
        [load_measure(Path(measures_folder) / "view_data")],
    )
    result = run_energy_simulation(files, example_epw)

    assert result["sql"] == tmp_path / "run" / "eplusout.sql"
    assert (tmp_path / "reports" / "view_data_report.html").is_file()
    assert not (tmp_path / "run" / "data_point.zip").exists()
    # OpenStudio keeps the text of EnergyPlus until the end, so the days come from
    # the result file.
    err = capfd.readouterr().err
    assert "58/59" in err
    assert "59/59" in err
    assert "INFO:     OpenStudio: Simulation at " in err
    assert "DEBUG:    OpenStudio: EnergyPlus Starting" in err


def test_log_shows_a_month_of_a_slow_run_only_once(
    tmp_path: Path,
    example_epw: Path,
    require_openstudio: None,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    osm_file = tmp_path / "in.osm"
    osw_file = tmp_path / "workflow.osw"
    run_folder = tmp_path / "run"
    run_folder.mkdir()
    for name in ("in.osm", "workflow.osw", "run/pre-preprocess.idf"):
        (tmp_path / name).touch()
    (run_folder / "in.idf").write_text("RunPeriod, Winter, 1, 1, 2006, 3, 31, 2006;")
    result_file = run_folder / "eplusout.eso"
    result_file.write_text("A previous run\n2,365,12,31, 0,24,0.00,60.00,Sunday\n")

    def fake_run_engine(
        *_arguments: object,
        total: int,
        follow: Callable[["tqdm[NoReturn]"], Optional[str]],
        **_options: object,
    ) -> None:
        messages: List[Optional[str]] = []
        with tqdm(total=total, disable=True) as bar:
            messages.append(follow(bar))
            for day in (29, 30, 30, 30, 31):
                date = f"{(day - 1) // 31 + 1:2},{(day - 1) % 31 + 1:2}"
                with result_file.open("a") as file:
                    _ = file.write(f"7,20.5\n2,{day},{date}, 0, 1,0.00,60.00,Sunday\n")
                messages.append(follow(bar))
            assert (bar.n, bar.total) == (30, 90)
        assert messages == [None, None, "Simulation at 01/30", None, None, None]
        (run_folder / "eplusout.sql").touch()

    monkeypatch.setattr(energy_run, "run_engine", fake_run_engine)
    result = run_energy_simulation(
        {"osm": osm_file, "osw": osw_file, "idf": None, "sim_params": None},
        example_epw,
    )

    assert result["sql"] == run_folder / "eplusout.sql"


@pytest.mark.engine
def test_failed_runs_raise_the_reason(
    tmp_path: Path,
    example_hbjson: Path,
    example_epw: Path,
    require_openstudio: None,
) -> None:
    broken_model = tmp_path / "broken.osm"
    broken_model.write_text("This is no model.")
    with pytest.raises(RuntimeError, match="Failed to load OSM file"):
        run_osm_simulation(broken_model, example_epw)

    # A measure makes OpenStudio run EnergyPlus.
    measures_folder = cast(str, energy_folders.lbt_measures_path)
    files = write_hbjson_2_osm(
        example_hbjson,
        example_epw,
        tmp_path / "measure",
        WEEK,
        [load_measure(Path(measures_folder) / "view_data")],
        [None, "Construction, Broken, NoMaterial;"],
    )
    assert files["osw"] is not None
    with pytest.raises(RuntimeError, match=r"^ +\*\*  Fatal  \*\* Errors occurred"):
        run_energy_simulation(files, example_epw)


def test_added_text_belongs_only_to_its_own_run(
    tmp_path: Path,
    example_epw: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    model = "Version, 25.1;\n! \u00b0C\n"
    idf_file = tmp_path / "my_model.idf"
    # Not every program writes UTF-8.
    idf_file.write_text(model, encoding="latin-1")
    simulated: List[str] = []

    def fake_run_engine(
        _name: str,
        _command: Sequence[str],
        folder: Path,
        *_arguments: object,
        **_options: object,
    ) -> None:
        simulated.append((folder / "in.idf").read_text(encoding="latin-1"))
        (folder / "eplusout.sql").touch()

    monkeypatch.setattr(energy_folders, "_energyplus_path", str(tmp_path))
    monkeypatch.setattr(energy_run, "run_engine", fake_run_engine)
    # The second one is the file that the first one simulated.
    for file in (idf_file, tmp_path / "in.idf"):
        for texts in (["! One"], [None, "! Two"], None):
            run_idf_simulation(file, example_epw, texts)

    for first, second, third in (simulated[:3], simulated[3:]):
        assert first.startswith(model) and first.endswith("! One")
        assert second == first.replace("! One", "! Two")
        assert third == model
    assert idf_file.read_text(encoding="latin-1") == model


@pytest.mark.parametrize("has_sql", [True, False])
def test_only_files_that_nobody_needs_are_deleted(
    has_sql: bool,
    tmp_path: Path,
    example_epw: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    idf_file = tmp_path / "my_model.idf"
    idf_file.write_text("Version, 25.1;")
    (tmp_path / "my_notes.txt").touch()

    def fake_run_engine(
        _name: str,
        _command: Sequence[str],
        folder: Path,
        *_arguments: object,
        **_options: object,
    ) -> None:
        # EnergyPlus only writes the drawing if the model asks for it.
        for name in ("eplusout.audit", "eplusout.eso", "eplusout.dxf"):
            (folder / name).touch()
        if has_sql:
            (folder / "eplusout.sql").touch()

    monkeypatch.setattr(energy_folders, "_energyplus_path", str(tmp_path))
    monkeypatch.setattr(energy_run, "run_engine", fake_run_engine)
    with nullcontext() if has_sql else pytest.raises(RuntimeError, match="an SQL file"):
        run_idf_simulation(idf_file, example_epw)

    # Without the SQL file, the .eso file is the only one with the values.
    assert {file.name for file in tmp_path.iterdir()} == {
        "my_model.idf",
        "my_notes.txt",
        "in.idf",
        "eplusout.dxf",
        *(("eplusout.sql",) if has_sql else ("eplusout.audit", "eplusout.eso")),
    }


def test_models_in_a_loop_keep_their_own_results(
    tmp_path: Path,
    example_hbjson: Path,
    example_epw: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    def fake_run_engine(
        _name: str,
        _command: Sequence[str],
        folder: Path,
        *_arguments: object,
        **_options: object,
    ) -> None:
        # The result tells which model was simulated.
        shutil.copy(folder / "in.idf", folder / "eplusout.sql")

    simulation_folder = tmp_path / "simulation"
    monkeypatch.setattr(
        hb_folders, "_default_simulation_folder", str(simulation_folder)
    )
    monkeypatch.setattr(energy_folders, "_energyplus_path", str(tmp_path))
    monkeypatch.setattr(energy_run, "run_engine", fake_run_engine)
    results: Dict[str, Path] = {}
    for name in ("first", "second"):
        model = cast(Model, Model.from_hbjson(str(example_hbjson)))
        model.display_name = f"The {name} model"
        model_file = tmp_path / f"{name}.hbjson"
        model_file.write_text(json.dumps(model.to_dict()))
        files = write_hbjson_2_osm(model_file, example_epw, sim_par=WEEK)
        results[name] = run_energy_simulation(files, example_epw)["sql"]

    for name, result in results.items():
        assert result == simulation_folder / name / "openstudio/run/eplusout.sql"
        assert f"The {name} model" in result.read_text()


def test_sizing_accepts_the_file_of_weather_to_ddy(
    tmp_path: Path,
    example_epw: Path,
) -> None:
    ddy_file = weather_to_ddy(example_epw, folder=tmp_path)

    assert len(sizing_parameter(ddy_file).design_days) == 2
    assert len(sizing_parameter(str(ddy_file)).design_days) == 2


def test_output_folder_keeps_other_files(
    tmp_path: Path,
    example_hbjson: Path,
    example_epw: Path,
) -> None:
    other_result = tmp_path / "point_in_time_grid" / "test_grid.res"
    old_result = tmp_path / "run" / "eplusout.sql"
    for file in (other_result, old_result):
        file.parent.mkdir()
        file.touch()

    write_hbjson_2_osm(example_hbjson, example_epw, tmp_path, WEEK)

    assert other_result.is_file()
    assert not old_result.exists()


@pytest.mark.parametrize(
    ("last_day", "expected_days", "days"),
    [
        ("2,         !- End Month\n  28;        !- End Day of Month\n", 90, 90),
        # Without a year, EnergyPlus simulates until the next leap year.
        ("2, 29;", 821, 456),
        ("11, 30, 2008;", 365, 731),
    ],
)
def test_energyplus_bar_counts_the_days_of_the_run_period(
    last_day: str,
    expected_days: int,
    days: int,
    tmp_path: Path,
    example_epw: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    idf_file = tmp_path / "in.idf"
    idf_file.write_text(
        "RunPeriodControl:DaylightSavingTime, 1/1, 1/2;\n"
        + "RunPeriod,\n"
        + "  Winter,    !- Name\n"
        + "  12,        !- Begin Month\n"
        + "  1,         !- Begin Day of Month\n"
        + "  ,          !- Begin Year\n"
        + f"  {last_day}\n"
        + "Timestep, 1;\n"
    )
    progress: List[Tuple[float, Optional[float]]] = []

    def fake_run_engine(
        _name: str,
        command: Sequence[str],
        folder: Path,
        _unit: str,
        read_line: Callable[["tqdm[NoReturn]", str], Tuple[int, str]],
        *,
        total: int,
        **_options: object,
    ) -> None:
        # EnergyPlus must not find the .stat file of the weather file.
        weather_file = Path(command[command.index("-w") + 1])
        assert [file.name for file in weather_file.parent.iterdir()] == [
            example_epw.name
        ]
        with tqdm(total=total, disable=True) as bar:
            progress.append((bar.n, bar.total))
            for level, line in (
                (logging.DEBUG, "Warming up {1}"),
                (logging.INFO, "Starting Simulation at 12/01/2006 for WINTER"),
                (logging.DEBUG, "Updating Shadowing Calculations, Start Date=12/31"),
                (logging.INFO, "Continuing Simulation at 12/31/2006 for WINTER"),
            ):
                assert read_line(bar, line) == (level, line)
            progress.append((bar.n, bar.total))
        (folder / "eplusout.sql").touch()

    monkeypatch.setattr(energy_folders, "_energyplus_path", str(tmp_path))
    monkeypatch.setattr(energy_run, "run_engine", fake_run_engine)
    run_idf_simulation(idf_file, example_epw)

    # EnergyPlus selects the year, so its first date corrects the number of days.
    assert progress == [(0, expected_days), (30, days)]
    assert [file.name for file in tmp_path.iterdir()] == ["eplusout.sql", "in.idf"]
