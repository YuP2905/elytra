from __future__ import annotations

# Example 2: use your own engines, and calculate the illuminance of every hour.
# Your own engines only need configure_runtime(...).

from pathlib import Path

from elytra_component.honeybee.core import configure_runtime
from elytra_component.honeybee.energy import (
    run_energy_simulation,
    write_hbjson_2_osm,
)
from elytra_component.honeybee.radiance import (
    load_sun_up_hours,
    read_annual_raw,
    run_annual,
)
from elytra_component.ladybug.data import calculate_hoy
from elytra_component.logger import logger
from honeybee_energy.config import folders as energy_folders
from honeybee_radiance.config import folders as radiance_folders

EXAMPLE_DIR = Path(__file__).parent / "example"
HBJSON = EXAMPLE_DIR / "model" / "baseline.hbjson"
EPW = EXAMPLE_DIR / "weather" / "USA_CA_San_Francisco" / "USA_CA_San.Francisco-Presidio.994016_TMYx.epw"
EP_OUTPUT = Path("./outputs/usage_ex_2/energy")
RD_OUTPUT = Path("./outputs/usage_ex_2/radiance")

if __name__ == "__main__":
    # Hides the details that the engines print.
    logger.setLevel("INFO")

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

    # Hourly illuminance of a whole year with Radiance
    daylight = run_annual(
        HBJSON,
        EPW,
        folder=RD_OUTPUT,
        silent=False
    )
    print("Radiance:", radiance_folders.radbin_path)

    # One row per sensor, one column per hour with daylight. The other hours are dark.
    hours = load_sun_up_hours(daylight["results"] / "sun-up-hours.txt")
    noon = calculate_hoy(month=6, day=21, hour=12)[0]
    for window_group, illuminance in read_annual_raw(daylight).items():
        for grid, lux in illuminance["total"].items():
            print(f"Hourly illuminance (lux) of {grid}, {window_group}: {lux.shape}")
            print(lux)
            print("21 June, 12:00:", lux[:, hours == noon])
