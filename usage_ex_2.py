from __future__ import annotations

# Example 2: use your own engines.
# The only difference to example 1 is configure_runtime(...).

from pathlib import Path

from honeybee_energy.config import folders as energy_folders
from honeybee_radiance.config import folders as radiance_folders

from elytra_component.honeybee.core import configure_runtime
from elytra_component.honeybee.energy import (
    run_energy_simulation,
    write_hbjson_2_osm,
)
from elytra_component.honeybee.radiance import (
    certain_illuminance,
    read_pit_results,
    run_pit_grid,
)

EXAMPLE_DIR = Path(__file__).parent / "example"
HBJSON = EXAMPLE_DIR / "model" / "baseline.hbjson"
EPW = EXAMPLE_DIR / "weather" / "USA_CA_San_Francisco" / "USA_CA_San.Francisco-Presidio.994016_TMYx.epw"
EP_OUTPUT = "./outputs/energy"
RD_OUTPUT = "./outputs/radiance"

if __name__ == "__main__":
    # One folder with all engines. Call it once, before the first simulation.
    configure_runtime("D:\\LadybugEngines\\1.10.0")

    # Or select single engines. The others stay as they are.
    # configure_runtime(
    #     openstudio_path="D:\\LadybugEngines\\1.10.0\\openstudio\\bin",
    #     radiance_path="D:\\LadybugEngines\\1.10.0\\radiance",
    # )

    # Your own constructions, schedules and program types, in addition to the
    # official ones.
    # configure_runtime(standards_folder="D:\\path\\to\\standards")

    # Energy simulation with OpenStudio and EnergyPlus
    # silent=True only shows the progress bar, without the messages of the engine.
    files = write_hbjson_2_osm(
        HBJSON,
        EPW,
        folder=EP_OUTPUT
    )
    energy = run_energy_simulation(
        files,
        EPW,
        silent=False
    )
    print("EnergyPlus:", energy_folders.energyplus_exe)
    print("Result file:", energy["sql"])

    # Daylight simulation with Radiance
    daylight = run_pit_grid(
        HBJSON,
        certain_illuminance(),
        folder=RD_OUTPUT,
        silent=False
    )
    print("Radiance:", radiance_folders.radbin_path)
    print("Illuminance (lux):", read_pit_results(daylight))
