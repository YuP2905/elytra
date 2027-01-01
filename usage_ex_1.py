from __future__ import annotations

# Example 1: use the engines of the installed Ladybug Tools.
# Nothing has to be set.

from pathlib import Path

from elytra_component.honeybee.energy import (
    run_energy_simulation,
    write_hbjson_2_osm,
)
from elytra_component.honeybee.radiance import (
    certain_illuminance,
    read_pit_results,
    run_pit_grid,
)
from elytra_component.logger import logger
from honeybee_energy.config import folders as energy_folders
from honeybee_radiance.config import folders as radiance_folders

EXAMPLE_DIR = Path(__file__).parent / "example"
HBJSON = EXAMPLE_DIR / "model" / "baseline.hbjson"
EPW = EXAMPLE_DIR / "weather" / "USA_CA_San_Francisco" / "USA_CA_San.Francisco-Presidio.994016_TMYx.epw"
EP_OUTPUT = Path("./outputs/usage_ex_1/energy")
RD_OUTPUT = Path("./outputs/usage_ex_1/radiance")


if __name__ == "__main__":
    # Hides the details that the engines print.
    logger.setLevel("INFO")

    # Energy simulation with OpenStudio and EnergyPlus
    # silent=False shows the messages of the engine above the progress bar.
    # silent=True only shows the progress bar.
    files = write_hbjson_2_osm(
        HBJSON,
        EPW,
        folder=EP_OUTPUT
    )
    energy = run_energy_simulation(
        files,
        EPW,
        silent=False,
    )
    print("EnergyPlus:", energy_folders.energyplus_exe)
    print("Result file:", energy["sql"])

    # Daylight simulation with Radiance
    daylight = run_pit_grid(
        HBJSON,
        certain_illuminance(),
        folder=RD_OUTPUT,
        silent=False,
    )
    print("Radiance:", radiance_folders.radbin_path)
    print("Illuminance (lux):", read_pit_results(daylight))
