from __future__ import annotations

# Example 3: run several simulations in a loop.
# It shows the output folders, a second progress bar, and the logger.

import logging
from pathlib import Path

from tqdm import tqdm

from elytra_component.honeybee.energy import (
    load_custom_result,
    run_energy_simulation,
    simulation_output,
    simulation_parameter,
    write_hbjson_2_osm,
)
from elytra_component.logger import LevelPrefixFormatter, logger

EXAMPLE_DIR = Path(__file__).parent / "example"
HBJSON = EXAMPLE_DIR / "model" / "baseline.hbjson"
EPW = EXAMPLE_DIR / "weather" / "USA_CA_San_Francisco" / "USA_CA_San.Francisco-Presidio.994016_TMYx.epw"
OUTPUT = Path("./outputs/usage_ex_3")
NORTHS = (0.0, 90.0, 180.0, 270.0)


def simulate(north: float) -> None:
    """Simulate the model with a north angle, and log its average temperature.

    Args:
        north: North angle in degrees, counterclockwise from the Y-axis.

    Returns:
        None.
    """
    files = write_hbjson_2_osm(
        HBJSON,
        EPW,
        folder=OUTPUT / f"{north:.0f}",
        sim_par=simulation_parameter(
            north=north,
            output=simulation_output(comfort_metrics=True),
        ),
    )
    energy = run_energy_simulation(
        files,
        EPW,
        # None: a finished bar disappears here, because it is inside another one.
        # True: it always stays. False: it always disappears.
        leave=None,
        # True: only the bar, without the messages of the engine.
        silent=False,
    )
    temperature = load_custom_result(
        energy["sql"],
        "Zone Operative Temperature",
    )[0]
    logger.info(f"North {north:.0f}: {temperature.average:.2f} C on average")


if __name__ == "__main__":
    # Also shows the details that the engines print.
    logger.setLevel("DEBUG")
    # Only shows problems and the progress bars.
    # logger.setLevel("WARNING")

    # Write the messages to a file, too.
    OUTPUT.mkdir(parents=True, exist_ok=True)
    log_file = logging.FileHandler(OUTPUT / "simulation.log", encoding="utf-8")
    log_file.setFormatter(LevelPrefixFormatter())
    logger.addHandler(log_file)

    for north in tqdm(NORTHS, desc="Models", dynamic_ncols=True):
        simulate(north)

    # Or two at the same time (from tqdm.contrib.concurrent import thread_map):
    # thread_map(simulate, NORTHS, max_workers=2, desc="Models", dynamic_ncols=True)
