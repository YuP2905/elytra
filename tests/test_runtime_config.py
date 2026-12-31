from __future__ import annotations

import json
import os
from pathlib import Path
from pkgutil import iter_modules
from shutil import which
import subprocess
from sysconfig import get_path
from typing import (
    Dict,
    Optional,
)

import pytest

from honeybee.config import folders as hb_folders
from honeybee_energy import lib as energy_lib
from honeybee_energy.config import folders as energy_folders
from honeybee_energy.lib.programtypes import program_type_by_identifier
from honeybee_energy.lib.schedules import schedule_by_identifier
from honeybee_energy.schedule.ruleset import ScheduleRuleset
from honeybee_radiance import lib as radiance_lib
from honeybee_radiance.config import folders as radiance_folders
from honeybee_radiance.lib.modifiers import modifier_by_identifier
from honeybee_radiance.modifier.material import Plastic
from ladybug.config import folders as lb_folders
from lbt_recipes.version import (
    EP_VERSION,
    OS_VERSION,
    RADIANCE_DATE,
)

from elytra_component.honeybee.core import configure_runtime
from elytra_component.honeybee.core.config import (
    STANDARDS_MODULES,
    recipe_environment,
)
from elytra_component.honeybee.energy import (
    run_idf_simulation,
    write_hbjson_2_osm,
)
from elytra_component.honeybee.energy.simulation import run as energy_run


@pytest.fixture(autouse=True)
def restore_upstream_folders(monkeypatch: pytest.MonkeyPatch) -> None:
    # The upstream folders are global, so monkeypatch has to put them back.
    for folders in (lb_folders, hb_folders, energy_folders, radiance_folders):
        values: Dict[str, object] = dict(vars(folders))
        for name, value in values.items():
            monkeypatch.setattr(folders, name, value)


def _fake_engine(folder: Path, name: str) -> Path:
    folder.mkdir(parents=True)
    (folder / (f"{name}.exe" if os.name == "nt" else name)).touch()
    return folder


def test_engine_folder_selects_all_engines(tmp_path: Path) -> None:
    openstudio = _fake_engine(tmp_path / "openstudio" / "bin", "openstudio")
    energyplus = _fake_engine(tmp_path / "openstudio" / "EnergyPlus", "energyplus")
    radiance = _fake_engine(tmp_path / "radiance" / "bin", "rad")
    measures = tmp_path / "resources" / "measures"
    (measures / "openstudio_results").mkdir(parents=True)
    gem = measures / "honeybee_openstudio_gem" / "lib"
    (gem / "measures").mkdir(parents=True)
    (gem / "files").mkdir()

    configure_runtime(tmp_path)

    assert energy_folders.openstudio_path == str(openstudio)
    assert energy_folders.energyplus_path == str(energyplus)
    assert energy_folders.lbt_measures_path == str(measures)
    assert energy_folders.honeybee_openstudio_gem_path == str(gem)
    assert radiance_folders.radbin_path == str(radiance)

    with pytest.raises(FileNotFoundError, match="resources"):
        configure_runtime(tmp_path / "resources")
    assert energy_folders.openstudio_path == str(openstudio)


def test_single_engines_and_output_folder(tmp_path: Path) -> None:
    openstudio = _fake_engine(tmp_path / "openstudio" / "bin", "openstudio")
    bundled = _fake_engine(tmp_path / "openstudio" / "EnergyPlus", "energyplus")
    standalone = _fake_engine(tmp_path / "standalone", "energyplus")
    radiance = _fake_engine(tmp_path / "radiance" / "bin", "rad").parent

    configure_runtime(
        openstudio_path=openstudio,
        radiance_path=radiance,
        simulation_folder=tmp_path / "simulation",
    )

    assert energy_folders.openstudio_path == str(openstudio)
    assert energy_folders.energyplus_path == str(bundled)
    assert radiance_folders.radiance_path == str(radiance)
    assert hb_folders.default_simulation_folder == str(tmp_path / "simulation")

    configure_runtime(energyplus_path=standalone)

    assert energy_folders.openstudio_path == str(openstudio)
    assert energy_folders.energyplus_path == str(standalone)


def test_own_standards_are_used_with_the_official_ones(tmp_path: Path) -> None:
    for name, item in {
        "constructions": None,
        "constructionsets": None,
        "schedules": ScheduleRuleset.from_constant_value("My Schedule", 1),
        "programtypes": None,
        "modifiers": Plastic("my_wall"),
        "modifiersets": None,
    }.items():
        (tmp_path / name).mkdir()
        if item is not None:
            (tmp_path / name / "own.json").write_text(json.dumps(item.to_dict()))
    default_folder = energy_folders.standards_data_folder

    configure_runtime(standards_folder=tmp_path)
    try:
        # An unknown name raises an error.
        schedule_by_identifier("My Schedule")
        modifier_by_identifier("my_wall")
        # From the defaults and from the DOE data of Ladybug Tools.
        schedule_by_identifier("Always On")
        program_type_by_identifier("2019::MediumOffice::ClosedOffice")
    finally:
        configure_runtime(standards_folder=default_folder)

    with pytest.raises(ValueError, match="My Schedule"):
        schedule_by_identifier("My Schedule")


def test_all_modules_with_standards_are_known() -> None:
    # A new release could add modules that also have to be read again.
    assert sorted(STANDARDS_MODULES) == sorted(
        f"{lib.__name__}.{module.name}"
        for lib in (energy_lib, radiance_lib)
        for module in iter_modules(lib.__path__)
    )


def test_recipe_processes_use_the_selected_radiance(tmp_path: Path) -> None:
    radiance = _fake_engine(tmp_path / "radiance" / "bin", "rad")
    command = which(os.path.join(get_path("scripts"), "honeybee-radiance"))
    assert command is not None
    before = dict(os.environ)

    configure_runtime(radiance_path=radiance.parent)
    output = subprocess.check_output(
        [command, "config"],
        env=recipe_environment(),
        text=True,
    )

    assert json.loads(output)["radbin_path"] == str(radiance)
    assert dict(os.environ) == before


@pytest.mark.engine
def test_engines_match_the_ladybug_tools_release(
    require_openstudio: None,
    require_radiance: None,
) -> None:
    assert energy_folders.openstudio_version == OS_VERSION
    assert energy_folders.energyplus_version == EP_VERSION
    assert radiance_folders.radiance_version_date == RADIANCE_DATE
    assert energy_folders.honeybee_openstudio_gem_path is not None


def test_default_output_folder_keeps_other_projects(
    tmp_path: Path,
    example_hbjson: Path,
    example_epw: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    other_result = tmp_path / "other_model" / "eplusout.sql"
    other_result.parent.mkdir()
    other_result.touch()
    monkeypatch.setattr(
        hb_folders, "default_simulation_folder", str(tmp_path)
    )
    # The next call deletes files, so never let it reach the real folder.
    assert hb_folders.default_simulation_folder == str(tmp_path)

    simulation_files = write_hbjson_2_osm(example_hbjson, example_epw)

    assert simulation_files["osm"].is_relative_to(
        tmp_path / example_hbjson.stem / "openstudio"
    )
    assert other_result.is_file()


def test_version_mismatch_is_reported_only_when_the_run_fails(
    tmp_path: Path,
    example_epw: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    _fake_engine(tmp_path / "EnergyPlus", "energyplus")
    configure_runtime(energyplus_path=tmp_path / "EnergyPlus")
    idf_file = tmp_path / "in.idf"
    idf_file.touch()
    sql_file = tmp_path / "eplusout.sql"
    err_file = tmp_path / "eplusout.err"
    failure: Optional[str] = None

    def fake_run_engine(*_args: object, **_options: object) -> Optional[str]:
        sql_file.touch()
        err_file.write_text(err_text)
        return failure

    monkeypatch.setattr(energy_run, "run_engine", fake_run_engine)
    version_warning = (
        '   ** Warning ** Version: in IDF="25.2" not the same as expected="25.1"\n'
    )

    err_text = version_warning
    result = run_idf_simulation(idf_file, example_epw)
    assert result["sql"] == sql_file

    err_text = version_warning + "   **  Fatal  ** Errors occurred.\n"
    failure = "The text of EnergyPlus"
    with pytest.raises(RuntimeError, match=r'IDF="25\.2".*configure_runtime'):
        run_idf_simulation(idf_file, example_epw)
