from __future__ import annotations

import logging
from pathlib import Path
from typing import (
    Callable,
    List,
    NoReturn,
    Optional,
    Sequence,
    Tuple,
    cast,
)

import pytest
from ladybug.analysisperiod import AnalysisPeriod
from tqdm import tqdm

from honeybee_energy.config import folders as energy_folders

from elytra_component.honeybee.energy import (
    load_eui,
    load_measure,
    load_result_dictionary,
    run_energy_simulation,
    run_idf_simulation,
    run_osm_simulation,
    run_osw_simulation,
    simulation_parameter,
    write_hbjson_2_osm,
)
from elytra_component.honeybee.energy.simulation import run as energy_run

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
    assert "EnergyPlus: Warming up" not in err
    # Text that Ladybug Tools and the OpenStudio SDK print would break a progress
    # bar, so it is logged.
    assert out == ""
    assert "WARNING:  OpenStudio: Expected 70 design condition fields" in err

    assert result["sql"].is_file()
    assert result["rdd"] is not None
    assert result["rdd"].is_file()

    eui = load_eui(result["sql"])
    output_names = load_result_dictionary(result["rdd"])

    assert eui["total_floor_area"] > 0.0
    assert eui["eui"] >= 0.0
    assert len(output_names) > 0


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
    # OpenStudio keeps the text of EnergyPlus until the end, so the days come from
    # the result file.
    err = capfd.readouterr().err
    assert "58/59" in err
    assert "59/59" in err
    assert "INFO:     OpenStudio: Simulation at " in err
    assert "EnergyPlus Starting" not in err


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
        ["Construction, Broken, NoMaterial;"],
    )
    assert files["osw"] is not None
    with pytest.raises(RuntimeError, match=r"^ +\*\*  Fatal  \*\* Errors occurred"):
        run_energy_simulation(files, example_epw)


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
