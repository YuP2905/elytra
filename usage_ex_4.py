from __future__ import annotations
from typing import (
    cast,
    TYPE_CHECKING,
)
if TYPE_CHECKING:
    from honeybee.room import Room as Hb_Room
    from honeybee_radiance.properties.model import ModelRadianceProperties
    from ladybug.datacollection import HourlyContinuousCollection
    from ladybug_geometry.geometry3d.mesh import Mesh3D as Lb_Mesh3D

# Example 4: draw results with ladybug_display, the official library for drawings.
# lbt-recipes installs it.

from pathlib import Path

from elytra.honeybee.radiance import (
    read_res_folder,
    run_daylight_factor,
)
from elytra.logger import logger
from honeybee.model import Model as Hb_Model
from honeybee_display.model import model_to_vis_set
from honeybee_radiance.sensorgrid import SensorGrid
from ladybug.color import Colorset
from ladybug.epw import EPW
from ladybug.hourlyplot import HourlyPlot
from ladybug.legend import LegendParameters
from ladybug_display.extension.hourlyplot import hourly_plot_to_vis_set
from ladybug_display.visualization import (
    AnalysisGeometry,
    VisualizationData,
    VisualizationSet,
)

EXAMPLE_DIR = Path(__file__).parent / "example"
HBJSON_FILE = EXAMPLE_DIR / "model" / "baseline.hbjson"
EPW_FILE = EXAMPLE_DIR / "weather" / "USA_CA_San_Francisco" / "USA_CA_San.Francisco-Presidio.994016_TMYx.epw"
OUTPUT = Path("./outputs/usage_ex_4")

# Other official color sets: nuanced(), viridis(), glare_study(), and so on.
# Hex codes for other libraries: [color.to_hex() for color in COLORS]
COLORS = Colorset.original()


if __name__ == "__main__":
    logger.setLevel("INFO")
    OUTPUT.mkdir(parents=True, exist_ok=True)

    # Hourly values of a year, here from the weather file. Hourly results of
    # EnergyPlus from load_custom_result(...) work in the same way.
    temperature = cast(
        "HourlyContinuousCollection",
        EPW(str(EPW_FILE)).dry_bulb_temperature,
    )
    hourly_plot = HourlyPlot(temperature, LegendParameters(colors=COLORS))
    # interactive=True: a browser shows the value under the mouse.
    svg = str(hourly_plot_to_vis_set(hourly_plot).to_svg(
        width=1200,
        height=400,
        interactive=True,
        render_3d_legend=True,
    ))
    (OUTPUT / "temperature.svg").write_text(svg, encoding="utf-8")

    # The example model has only one sensor. This grid has one every 0.5 m, at a
    # height of 0.8 m.
    hb_model = cast(Hb_Model, Hb_Model.from_hbjson(str(HBJSON_FILE)))
    hb_room = cast("Hb_Room", hb_model.rooms[0])
    mesh = cast("Lb_Mesh3D", hb_room.generate_grid(0.5, offset=0.8))
    # honeybee_radiance adds "radiance" at runtime, so type checkers do not know it.
    cast(
        "ModelRadianceProperties",
        getattr(hb_model.properties, "radiance"),
    ).sensor_grids = [SensorGrid.from_mesh3d("floor", mesh)]

    # One value per sensor, here the daylight factor.
    result = run_daylight_factor(
        hb_model.to_hbjson("sensor_grid", str(OUTPUT)),
        folder=OUTPUT / "radiance",
    )
    daylight_factor = read_res_folder(result["results"])["floor"]

    # color_by="None" only draws the edges of the room.
    drawing = cast(VisualizationSet, model_to_vis_set(hb_model, color_by="None"))
    drawing.add_geometry(
        AnalysisGeometry(
            "Daylight_Factor",
            [mesh],
            [
                VisualizationData(
                    daylight_factor.tolist(),
                    LegendParameters(colors=COLORS, title="%"),
                )
            ],
        )
    )
    svg = str(drawing.to_svg(view="SW", interactive=True, render_2d_legend=True))
    (OUTPUT / "daylight_factor.svg").write_text(svg, encoding="utf-8")
    print("Drawings:", OUTPUT.resolve())
