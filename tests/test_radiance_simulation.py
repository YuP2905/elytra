from __future__ import annotations

import logging
from pathlib import Path
from typing import (
    Callable,
    List,
    NoReturn,
    Optional,
    Tuple,
    cast,
)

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
    run_pit_grid,
    wea_from_epw,
)
from elytra_component.honeybee.radiance.simulation import run as radiance_run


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
        assert folder == tmp_path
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


@pytest.mark.engine
@pytest.mark.slow
def test_pit_grid_simulation_runs_and_reads_results(
    tmp_path: Path,
    example_hbjson: Path,
    require_radiance: None,
    capfd: pytest.CaptureFixture[str],
) -> None:
    result = run_pit_grid(
        example_hbjson,
        certain_illuminance(),
        folder=tmp_path / "radiance",
    )

    out, err = capfd.readouterr()
    for step in range(9):
        assert f"{step}/8" in err
    assert "INFO:     point_in_time_grid: Started running CreateOctree...\n" in err
    assert "Luigi" not in out + err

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
def test_annual_daylight_simulation_reads_raw_and_metrics(
    tmp_path: Path,
    example_hbjson: Path,
    example_epw: Path,
    require_radiance: None,
) -> None:
    wea = wea_from_epw(example_epw)
    result = run_annual(
        example_hbjson,
        wea,
        # The lowest accuracy that still finds the window. This test checks the
        # steps and the reading, not the accuracy of Radiance.
        radiance_parameters="-ab 1 -ad 64 -lw 0.001",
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

    total_values = raw_results[group_id]["total"]["test_grid"]
    direct_values = raw_results[group_id]["direct"]["test_grid"]
    assert total_values.shape[0] == 1
    assert direct_values.shape[0] == 1
    assert total_values.shape == direct_values.shape
    assert total_values.shape[1] > 0
    assert total_values.max() > 0.0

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
    assert grid_metrics["ase_hours"][0] >= 0.0
