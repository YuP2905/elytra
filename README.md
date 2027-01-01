<img src="assets/logo.svg" alt="Elytra Component logo" width="160" style="margin: 20px;" />

[![GitHub repository](https://img.shields.io/badge/GitHub-elytra--component-181717)](https://github.com/YuP2905/elytra-component) [![Python version](https://img.shields.io/badge/python-3.12-blue)](https://www.python.org/downloads/release/python-3120/) [![Documentation](https://img.shields.io/badge/docs-README-brightgreen)](#installation)

`elytra-component` is a Python toolkit for batch building performance simulation. It is used to run Honeybee Energy and Honeybee Radiance workflows outside Rhino and Grasshopper.

It focuses on OpenStudio / EnergyPlus and Radiance batch simulation and result reading.

## Scope

- Use HBJSON models as input, use Honeybee Energy to generate OpenStudio Workflow / EnergyPlus simulation files, and run energy simulations.
- Use HBJSON models as input, use Honeybee Radiance and lbt-recipes to organize and run Radiance daylight simulation recipes.
- Read EnergyPlus / OpenStudio output files, including SQL, RDD, ZSZ, and HTML reports.
- Read Radiance recipe output folders, including annual daylight, point-in-time, daylight factor, irradiance, cumulative radiation, and direct sun-hours results.
- Compute daylight metrics such as DA, cDA, UDI, ASE, and sDA from Radiance annual illuminance matrices.
- Support parametric studies, batch simulation, and result aggregation. It can be used as a simulation evaluation backend for optimization algorithms, machine learning, deep learning, reinforcement learning, and similar methods, providing reusable result data and performance metrics.

`elytra-component` is a lightweight wrapper layer built on top of the Ladybug Tools ecosystem. It does not reimplement the core capabilities of Honeybee, OpenStudio, EnergyPlus, Radiance, or lbt-recipes. Instead, it provides Python interfaces that are more suitable for batch simulation, scripted execution, and result reading on top of these official tools and runtimes.

The goal of this package is to reuse and organize upstream project capabilities, not to replace or weaken upstream project contributions. The related simulation capabilities, model structures, recipe system, and runtimes all come from Ladybug Tools and its official dependency ecosystem.

`elytra-component` is not responsible for Honeybee model creation, general geometry modeling, or visualization wrappers. It also does not replace Honeybee, OpenStudio, EnergyPlus, Radiance, or lbt-recipes.

This package uses existing HBJSON files as input. HBJSON files can come from Rhino/Grasshopper, the Honeybee Python SDK, or any other modeling workflow compatible with Honeybee Schema.

## Installation

Install the latest version directly from GitHub with `pip`:

```cmd
pip install git+https://github.com/YuP2905/elytra-component.git
```

This can take a few minutes, because `pip` tries many package versions.

For projects managed by `uv`, add this setting to the `pyproject.toml` of your project:

```toml
[tool.uv]
# Keeps SyntaxWarnings of other packages away.
compile-bytecode = true
```

Then add the package:

```cmd
uv add git+https://github.com/YuP2905/elytra-component.git
```

To download the source code and install it locally:

```cmd
git clone https://github.com/YuP2905/elytra-component.git
cd elytra-component
pip install .
```

For an editable development installation with the tested package versions, run this in the source folder:

```cmd
uv sync
```

These commands install `elytra-component` and its Python dependencies. Python 3.12 is required. The Ladybug Tools packages are those of the formal [Ladybug Tools 1.10.0 release](https://discourse.ladybug.tools/t/ladybug-tools-for-grasshopper-1-10-0-release/40026).

The Python package itself does not include the OpenStudio, EnergyPlus, or Radiance runtimes. To run new Energy or Radiance simulations, the engines have to be available as described in [Runtime Modes](#runtime-modes).

If you only read existing simulation results, OpenStudio, EnergyPlus, and Radiance do not need to be configured.

## Runtime Modes

`elytra-component` supports three usage modes:

1. [Mode 1: Ladybug Tools / Pollination](#mode-1-ladybug-tools--pollination)
2. [Mode 2: Your Own Engines](#mode-2-your-own-engines)
3. [Mode 3: Read Existing Simulation Results Only](#mode-3-read-existing-simulation-results-only)

The first two modes can run Energy and Radiance simulations. The third mode only uses result reading and post-processing features.

[usage_ex_1.py](usage_ex_1.py) is a complete example for Mode 1, and [usage_ex_2.py](usage_ex_2.py) for Mode 2. The second one also shows how to read the illuminance of every hour. To run many models, see [Several Simulations](#several-simulations).

`elytra-component 0.1.0` needs the engines of Ladybug Tools 1.10.0:

```text
OpenStudio CLI: 3.10.0
OpenStudio bundled EnergyPlus: 25.1.0
Radiance: 5.4, 2023-11-05 LBNL
```

If you use other versions, validate them yourself.

To see which engines your program uses, add this to it:

```python
from honeybee_energy.config import folders as energy_folders
from honeybee_radiance.config import folders as radiance_folders

print(energy_folders.openstudio_exe, energy_folders.openstudio_version_str)
print(energy_folders.energyplus_exe, energy_folders.energyplus_version_str)
print(radiance_folders.radbin_path, radiance_folders.radiance_version_str)
```

`None` means that the engine was not found.

## Mode 1: Ladybug Tools / Pollination

If Ladybug Tools 1.10.0 is installed, its engines are found automatically. Nothing has to be configured.

The default installation root is usually:

```text
%LBT_ROOT% = C:\Program Files\ladybug_tools
```

This installation folder contains OpenStudio, EnergyPlus, Radiance, OpenStudio measures, and the official Ladybug Tools Python environment. `elytra-component` does not run inside Rhino or Grasshopper, and it does not depend on Grasshopper component execution logic. It only reuses the simulation runtimes and resource files in this installation folder. It runs in its own Python 3.12 environment and not in the Python 3.10 of the installation.

Therefore, Rhino / Grasshopper can be used as a source of HBJSON models, but it is not the runtime environment of `elytra-component`.

The paths directly related to this package are mainly:

```text
%LBT_ROOT%
├─ openstudio
│  ├─ bin
│  └─ EnergyPlus
├─ radiance
│  ├─ bin
│  └─ lib
└─ resources
   └─ measures
```

Where:

- `openstudio\bin` provides `openstudio.exe`, which is used to run OpenStudio workflows.
- `openstudio\EnergyPlus` provides the EnergyPlus runtime bundled with OpenStudio.
- `radiance\bin` provides Radiance command-line tools.
- `radiance\lib` provides the library files required by Radiance.
- `resources\measures` provides the measures used by Honeybee Energy / OpenStudio workflows.

If the installation contains other engine versions, leave it as it is and use [Mode 2](#mode-2-your-own-engines).

## Mode 2: Your Own Engines

Use this mode if Ladybug Tools is not installed, if it contains other engine versions, or if simulations should not depend on it. Select the engines in your own code, before the first simulation:

```python
from elytra_component.honeybee.core import configure_runtime

configure_runtime(r"D:\path\to\engines")
```

Nothing is saved to disk. The setting applies to this program only, so a new Python environment needs no extra step, and other programs such as Grasshopper keep their own engines.

To change single engines, name only these. The others stay as they are:

```python
configure_runtime(
    openstudio_path=r"D:\path\to\openstudio\bin",
    radiance_path=r"D:\path\to\radiance",
)
```

`openstudio_path` also selects the EnergyPlus that comes with this OpenStudio. Use `energyplus_path` for another one.

To create the engine folder:

1. Download the official archives:
   - OpenStudio with EnergyPlus: `OpenStudio-3.10.0+86d7e215a1-Windows.tar.gz` from [OpenStudio 3.10.0](https://github.com/NatLabRockies/OpenStudio/releases/tag/v3.10.0)
   - Radiance: `Radiance_4ee32974_Windows.zip` from [Radiance 5.4](https://github.com/LBNL-ETA/Radiance/releases/tag/rad5R4)
   - Measures: the source code of [lbt-measures 0.3.2](https://github.com/ladybug-tools/lbt-measures/releases/tag/v0.3.2) and [honeybee-openstudio-gem 2.38.23](https://github.com/ladybug-tools/honeybee-openstudio-gem/releases/tag/v2.38.23)

2. Extract them into one folder of your choice, with these folder names. The four folders in `lib` of lbt-measures belong directly in `measures`:

   ```text
   D:\path\to\engines
   ├─ openstudio
   │  ├─ bin
   │  └─ EnergyPlus
   ├─ radiance
   │  ├─ bin
   │  └─ lib
   └─ resources
      └─ measures
         ├─ efficiency_standard
         ├─ honeybee_openstudio_gem
         │  └─ lib
         ├─ inject_idf
         ├─ openstudio_results
         └─ view_data
   ```

Linux support is planned but not tested yet. The folder layout and the code are the same there, with the Linux archives of the same releases.

## Output Folder

Use `folder` to choose where a simulation writes its results:

```python
files = write_hbjson_2_osm(hbjson_file, epw_file, folder="outputs/energy")
energy = run_energy_simulation(files, epw_file)

daylight = run_pit_grid(hbjson_file, sky, folder="outputs/radiance")
```

| Function | Results with `folder="outputs"` |
| --- | --- |
| `write_hbjson_2_osm`, then `run_energy_simulation` | `outputs/run` |
| `run_osm_simulation` | `outputs/run` |
| `run_idf_simulation` | `outputs` |
| `run_pit_grid` | `outputs/point_in_time_grid` |
| `run_annual` | `outputs/annual_daylight_enhanced` |
| Other Radiance functions | `outputs/<name of the recipe>` |

`run_osw_simulation` has no `folder`. It uses the folder of the OSW file, because the paths in this file are relative to it.

A new run replaces its own previous results and leaves other files in the folder alone.

Without `folder`, the results of an HBJSON model are written to the default simulation folder, in a subfolder named after the model. The results of an IDF or OSM file are written next to this file. EnergyPlus simulates a copy of the IDF file with the name `in.idf`, so your own file is not changed. To change the default simulation folder:

```python
configure_runtime(simulation_folder=r"D:\path\to\simulations")
```

## Result Files

After a successful simulation, the files in these two tables stay. The files that only the engines need are deleted, because they are often larger than the results. After a failed simulation, all files stay, so that you can look for the reason.

**Energy**

| File | Content |
| --- | --- |
| `run/eplusout.sql` | All results. The `load_...` functions read this file |
| `run/eplustbl.htm` | Summary report for the web browser |
| `run/epluszsz.csv` | Loads of the rooms on the design days, if the rooms are heated or cooled |
| `run/eplusout.err` | Warnings and errors |
| `run/eplusout.rdd`, `run/eplusout.mdd` | Names of all outputs and meters that you can request |
| `run/eplusout.eio` | Areas, constructions, and sizes that EnergyPlus used |
| `in.osm`, `run/in.idf` | The model for OpenStudio and for EnergyPlus |
| `schedules` | Schedules with one value per hour, if the model has any |
| `workflow.osw`, `out.osw`, `reports` | Steps of OpenStudio and reports of the measures, only with measures or `run_osm_simulation` |

`run_idf_simulation` writes directly into the output folder, without the subfolder `run`. Files that you request yourself, for example a drawing, also stay.

**Radiance**

`<grid>` is the name of a sensor grid. A `.res` file and a metric have one value per sensor.

| Function | File | Content |
| --- | --- | --- |
| `run_annual` | `results/<window group>/<state>/total/<grid>.npy` | Illuminance in lux: one row per sensor, one column per hour with daylight |
| | `results/<window group>/<state>/direct/<grid>.npy` | The same for the direct sunlight only, not with `enhanced=False` |
| | `results/sun-up-hours.txt` | Hour of the year of each column, `load_sun_up_hours` reads it |
| | `metrics/da`, `cda`, `udi`, `udi_lower`, `udi_upper` | Metrics in % |
| | `grid_summary.csv` | Mean, minimum, and maximum of the metrics of each grid |
| `run_pit_grid` | `results/pit/<grid>.res` | Illuminance in lux, or the `metric` that you select |
| `run_daylight_factor` | `results/<grid>.res` | Daylight factor in % |
| | `grid_summary.csv` | Mean, minimum, and maximum of each grid |
| `run_annual_irradiance` | `results/total/<grid>.ill`, `results/direct/<grid>.ill` | Irradiance in W/m2 for each hour with daylight, in total and from direct sunlight |
| | `metrics/average_irradiance`, `peak_irradiance` | Irradiance in W/m2 |
| | `metrics/cumulative_radiation` | Radiation in kWh/m2 |
| `run_cumulative_radiation` | `results/average_irradiance` | Irradiance in W/m2 |
| | `results/cumulative_radiation` | Radiation in kWh/m2 |
| `run_direct_sun_hours` | `results/cumulative/<grid>.res` | Number of hours with direct sun |
| | `results/direct_sun_hours/<grid>.ill` | 1 for each hour with direct sun, otherwise 0 |

Windows that belong to no group are in `__static_apertures__/default`. The small `.json` files next to the results describe the grids, and the reading functions need them.

To keep all files of a Radiance simulation, use `recipe_settings(reload_old=True)`:

```python
run_annual(hbjson_file, wea, recipe_settings(reload_old=True))
```

The next run with this setting uses these files again and only calculates what is missing. It does not notice if the model or the parameters have changed.

## Standard Data

Constructions, schedules, and program types that your code uses by name, for example with `schedule_by_identifier("Always On")`, come from the official data of Ladybug Tools. If Ladybug Tools is not installed, for example on Linux, they come from the Python packages that are installed together with `elytra-component`.

To add your own data, name its folder:

```python
configure_runtime(standards_folder=r"D:\path\to\standards")
```

All six subfolders have to exist, but they can be empty:

```text
D:\path\to\standards
├─ constructions
├─ constructionsets
├─ schedules
├─ programtypes
├─ modifiers
└─ modifiersets
```

Without this setting, your own data comes from `%APPDATA%\ladybug_tools\standards` on Windows, the library that Grasshopper also uses.

An HBJSON model contains its own constructions, schedules, and program types, so this setting does not change its simulation.

## Progress Bar

Every simulation shows a progress bar, which is as wide as the terminal. While the engine runs, its messages appear above the bar:

```text
INFO:     EnergyPlus started: D:\outputs\energy\run
INFO:     EnergyPlus: Beginning Primary Simulation
INFO:     EnergyPlus: Starting Simulation at 01/01/2006 for RUN PERIOD 1
INFO:     EnergyPlus: Continuing Simulation at 01/31/2006 for RUN PERIOD 1
EnergyPlus:   8%|██▋                             | 30/365 [00:03<00:33, 10.00day/s, 01/31]
```

EnergyPlus counts the simulated days, and Radiance the steps of its recipe:

```text
INFO:     point_in_time_grid: ...finished running CreateOctree in 0:00:01
INFO:     point_in_time_grid: Started running PointInTimeGridRayTracingLoop...
point_in_time_grid:  62%|███████████████▋         | 5/8 [00:07, PointInTimeGridRayTracingLoop]
```

A recipe divides many sensors into parts and runs some steps once for each part. The bar then shows how many of the parts are finished, for example `DirectSky 3/10`. The steps take very different times, so this bar shows no remaining time.

If the model uses measures, OpenStudio runs EnergyPlus and keeps its messages until the end. During such a run, the bar and the log only show the simulated date.

All functions that run a simulation have these two parameters:

- `leave` tells whether the finished bar stays on the screen. By default, it stays, but it disappears if it is inside another `tqdm` loop. `True` always keeps it, and `False` always removes it.
- `silent=True` keeps the messages of the run out of the log, for example in a long loop. The bar is still shown, and so is an error. To hide the bar, too, set the environment variable `TQDM_DISABLE=1`.

If a simulation fails, the function raises an error with the reason that the engine printed.

## Log Messages

Messages are written above the progress bars. Your own code can use the same logger:

```python
from elytra_component.logger import logger

logger.info("My message")

logger.setLevel("DEBUG")    # Also shows the details that the engines print.
logger.setLevel("WARNING")  # Only shows problems and the progress bars.
```

[usage_ex_3.py](usage_ex_3.py) also writes the messages to a file.

## Several Simulations

[usage_ex_3.py](usage_ex_3.py) runs several Energy simulations, one after another or at the same time.

Every simulation writes files with the same names, such as `in.idf`, so each one needs its own folder. In a loop over HBJSON models, this is already the case if you leave `folder` out, because the default folder has the file name of the model. If you use `folder`, give each model a different one. This is also necessary if models in different places have the same file name:

```python
for hbjson_file in Path("models").glob("*.hbjson"):
    files = write_hbjson_2_osm(hbjson_file, epw_file, folder=Path("outputs") / hbjson_file.stem)
    energy = run_energy_simulation(files, epw_file)
```

With the same `folder` for all models, each one would replace the results of the one before. The same happens to several IDF or OSM files that are in one folder, unless you use `folder`.

Radiance simulations can also run at the same time, each with its own `folder`. Each of them already uses all processor cores, so this saves time only for small models.

## Mode 3: Read Existing Simulation Results Only

If Energy or Radiance simulations have already been completed in another environment, you can use only the result reading and post-processing features of `elytra-component`.

This mode does not require OpenStudio, EnergyPlus, or Radiance runtimes to be configured.

Readable results include:

- EnergyPlus / OpenStudio output files, such as SQL, RDD, ZSZ, and HTML reports.
- Radiance recipe output folders, such as annual daylight, point-in-time, daylight factor, irradiance, cumulative radiation, and direct sun-hours results.
- Radiance annual illuminance matrices, from which DA, cDA, UDI, ASE, sDA, and other metrics can be computed.

This mode can only read and process existing results. It cannot run new Energy or Radiance simulations.
