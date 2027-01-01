<img src="assets/logo.svg" alt="Elytra logo" width="160" style="margin: 20px;" />

[![GitHub repository](https://img.shields.io/badge/GitHub-elytra-181717)](https://github.com/YuP2905/elytra) [![Python version](https://img.shields.io/badge/python-3.12-blue)](https://www.python.org/downloads/release/python-3120/) [![Documentation](https://img.shields.io/badge/docs-README-brightgreen)](#installation)

`elytra` is a Python toolkit for batch building performance simulation. It is used to run Honeybee Energy and Honeybee Radiance workflows outside Rhino and Grasshopper.

It focuses on OpenStudio / EnergyPlus and Radiance batch simulation and result reading.

## Scope

- Use HBJSON models as input, use Honeybee Energy to generate OpenStudio Workflow / EnergyPlus simulation files, and run energy simulations.
- Use HBJSON models as input, use Honeybee Radiance and lbt-recipes to organize and run Radiance daylight simulation recipes.
- Read EnergyPlus / OpenStudio output files, including SQL, RDD, ZSZ, and HTML reports.
- Read Radiance recipe output folders, including annual daylight, point-in-time, daylight factor, irradiance, cumulative radiation, and direct sun-hours results.
- Compute daylight metrics such as DA, cDA, UDI, ASE, and sDA from Radiance annual illuminance matrices.
- Support parametric studies, batch simulation, and result aggregation. It can be used as a simulation evaluation backend for optimization algorithms, machine learning, deep learning, reinforcement learning, and similar methods, providing reusable result data and performance metrics.

`elytra` is a lightweight wrapper layer built on top of the Ladybug Tools ecosystem. It does not reimplement the core capabilities of Honeybee, OpenStudio, EnergyPlus, Radiance, or lbt-recipes. Instead, it provides Python interfaces that are more suitable for batch simulation, scripted execution, and result reading on top of these official tools and runtimes.

The goal of this package is to reuse and organize upstream project capabilities, not to replace or weaken upstream project contributions. The related simulation capabilities, model structures, recipe system, and runtimes all come from Ladybug Tools and its official dependency ecosystem.

`elytra` is not responsible for Honeybee model creation, general geometry modeling, or visualization wrappers. It also does not replace Honeybee, OpenStudio, EnergyPlus, Radiance, or lbt-recipes.

This package uses existing HBJSON files as input. HBJSON files can come from Rhino/Grasshopper, the Honeybee Python SDK, or any other modeling workflow compatible with Honeybee Schema.

## Installation

Install the latest version directly from GitHub with `pip`:

```cmd
pip install git+https://github.com/YuP2905/elytra.git
```

For projects managed by `uv`:

```cmd
uv add git+https://github.com/YuP2905/elytra.git
```

To download the source code and install it locally:

```cmd
git clone https://github.com/YuP2905/elytra.git
cd elytra
pip install .
```

For an editable development installation, run this in the source folder:

```cmd
uv sync
```

These commands install `elytra` and its Python dependencies. Python 3.12 is required. The Ladybug Tools packages have the same versions as the official [Ladybug Tools 1.10.0 release](https://github.com/ladybug-tools/lbt-grasshopper/wiki/1.4-Compatibility-Matrix).

The Python package itself does not include the OpenStudio, EnergyPlus, or Radiance runtimes. To run new Energy or Radiance simulations, the engines have to be available as described in [Runtime Modes](#runtime-modes).

If you only read existing simulation results, OpenStudio, EnergyPlus, and Radiance do not need to be configured.

## Runtime Modes

`elytra` supports three usage modes:

1. [Mode 1: Ladybug Tools / Pollination](#mode-1-ladybug-tools--pollination)
2. [Mode 2: Your Own Engines](#mode-2-your-own-engines)
3. [Mode 3: Read Existing Simulation Results Only](#mode-3-read-existing-simulation-results-only)

The first two modes can run Energy and Radiance simulations. The third mode only uses result reading and post-processing features.

Simulations need the engines of Ladybug Tools 1.10.0:

```text
OpenStudio CLI: 3.10.0
OpenStudio bundled EnergyPlus: 25.1.0
Radiance: 5.4, 2023-11-05 LBNL
```

If you use other versions, validate them yourself.

To print the engines in use:

```python
from honeybee_energy.config import folders as energy_folders
from honeybee_radiance.config import folders as radiance_folders

print(energy_folders.openstudio_exe, energy_folders.openstudio_version_str)
print(energy_folders.energyplus_exe, energy_folders.energyplus_version_str)
print(radiance_folders.radbin_path, radiance_folders.radiance_version_str)
```

`None` means that the engine was not found.

## Mode 1: Ladybug Tools / Pollination

The engines of an installed Ladybug Tools 1.10.0 are found automatically. No configuration is needed.

The default installation root is usually:

```text
%LBT_ROOT% = C:\Program Files\ladybug_tools
```

This installation folder contains OpenStudio, EnergyPlus, Radiance, OpenStudio measures, and the official Ladybug Tools Python environment. `elytra` does not run inside Rhino or Grasshopper, and it does not depend on Grasshopper component execution logic. It only reuses the simulation runtimes and resource files in this installation folder. It runs in its own Python 3.12 environment, not in the Python 3.10 of the installation.

Therefore, Rhino / Grasshopper can be used as a source of HBJSON models, but it is not the runtime environment of `elytra`.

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

If the installation contains other engine versions, use [Mode 2](#mode-2-your-own-engines).

## Mode 2: Your Own Engines

Use this mode if Ladybug Tools is not installed, contains other engine versions, or should not be used. Select the engines before the first simulation:

```python
from elytra.honeybee.core import configure_runtime

configure_runtime(r"D:\path\to\engines")
```

The setting applies only to the running program and is not saved. Other programs, such as Grasshopper, keep their own engines.

To select single engines:

```python
configure_runtime(
    openstudio_path=r"D:\path\to\openstudio\bin",
    radiance_path=r"D:\path\to\radiance",
)
```

`openstudio_path` also selects the EnergyPlus bundled with this OpenStudio. `energyplus_path` selects another EnergyPlus.

To create the engine folder:

1. Download the official archives:
   - OpenStudio with EnergyPlus: `OpenStudio-3.10.0+86d7e215a1-Windows.tar.gz` from [OpenStudio 3.10.0](https://github.com/NatLabRockies/OpenStudio/releases/tag/v3.10.0)
   - Radiance: `Radiance_4ee32974_Windows.zip` from [Radiance 5.4](https://github.com/LBNL-ETA/Radiance/releases/tag/rad5R4)
   - Measures: the source code of [lbt-measures 0.3.2](https://github.com/ladybug-tools/lbt-measures/releases/tag/v0.3.2) and [honeybee-openstudio-gem 2.38.23](https://github.com/ladybug-tools/honeybee-openstudio-gem/releases/tag/v2.38.23)

2. Extract them into one folder with this structure. The four folders in `lib` of lbt-measures belong directly in `measures`:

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

Linux is not tested yet. It needs the Linux archives of the same releases in the same folder structure.

## Mode 3: Read Existing Simulation Results Only

If Energy or Radiance simulations have already been completed in another environment, you can use only the result reading and post-processing features of `elytra`.

This mode does not require OpenStudio, EnergyPlus, or Radiance runtimes to be configured.

Readable results include:

- EnergyPlus / OpenStudio output files, such as SQL, RDD, ZSZ, and HTML reports.
- Radiance recipe output folders, such as annual daylight, point-in-time, daylight factor, irradiance, cumulative radiation, and direct sun-hours results.
- Radiance annual illuminance matrices, from which DA, cDA, UDI, ASE, sDA, and other metrics can be computed.

This mode can only read and process existing results. It cannot run new Energy or Radiance simulations.

## Examples

| File | Content |
| --- | --- |
| [usage_ex_1.py](usage_ex_1.py) | Mode 1: Energy simulation and point-in-time daylight simulation |
| [usage_ex_2.py](usage_ex_2.py) | Mode 2: Energy simulation and annual daylight simulation with hourly illuminance |
| [usage_ex_3.py](usage_ex_3.py) | Several Energy simulations in a loop, with a log file |
| [usage_ex_4.py](usage_ex_4.py) | Drawings with the official library `ladybug_display`: hourly temperature and daylight factor |

Radiance functions with a `weather` parameter accept an EPW file, a WEA file, or a Ladybug `Wea` object.

## Output Folder

`folder` sets the output folder of a simulation:

```python
files = write_hbjson_2_osm(hbjson_file, epw_file, folder="outputs/energy")
energy = run_energy_simulation(files, epw_file)

daylight = run_pit_grid(hbjson_file, sky, folder="outputs/radiance")
```

| Function | Results with `folder="outputs"` | Results without `folder` |
| --- | --- | --- |
| `write_hbjson_2_osm`, then `run_energy_simulation` | `outputs/run` | `<simulation folder>/<model>/openstudio/run` |
| `run_osm_simulation` | `outputs/run` | `run` next to the OSM file |
| `run_osw_simulation` | No `folder` parameter | `run` next to the OSW file |
| `run_idf_simulation` | `outputs` | Folder of the IDF file |
| Radiance functions | `outputs/<recipe>`, for example `outputs/point_in_time_grid` | `<simulation folder>/<model>/<recipe>` |

`<model>` is the file name of the HBJSON model. The default simulation folder is `C:\Users\<user>\simulation`. To change it:

```python
configure_runtime(simulation_folder=r"D:\path\to\simulations")
```

A new run replaces the previous results of the same simulation. Other files in the folder are not changed.

`run_idf_simulation` simulates a copy of the IDF file with the name `in.idf`. The IDF file itself is not changed.

## Result Files

After a successful simulation, only the files in these tables are kept. After a failed simulation, all files are kept.

**Energy**

| File | Content |
| --- | --- |
| `run/eplusout.sql` | All results, input of most `load_...` functions |
| `run/eplustbl.htm` | Summary report |
| `run/epluszsz.csv` | Zone loads on the design days, only with heated or cooled rooms, input of `load_zone_sizing` |
| `run/eplusout.err` | Warnings and errors |
| `run/eplusout.rdd` | Names of all available outputs, input of `load_result_dictionary` |
| `run/eplusout.mdd` | Names of all available meters |
| `run/eplusout.eio` | Areas, constructions, and sizes used by EnergyPlus |
| `in.osm`, `run/in.idf` | OpenStudio model and EnergyPlus model |
| `schedules` | Schedules with hourly values, only if the model has any |
| `workflow.osw`, `out.osw`, `reports` | OpenStudio workflow and reports of the measures, only with measures or `run_osm_simulation` |

`run_idf_simulation` has no `run` subfolder. Additional files that the model requests, for example drawings, are also kept.

**Radiance**

`<grid>` is the identifier of a sensor grid. `.res` files and metrics have one value per sensor.

| Function | File | Content |
| --- | --- | --- |
| `run_annual` | `results/<window group>/<state>/total/<grid>.npy` | Illuminance in lux: one row per sensor, one column per hour with daylight |
| | `results/<window group>/<state>/direct/<grid>.npy` | Illuminance from direct sunlight, not with `enhanced=False` |
| | `results/sun-up-hours.txt` | Hour of the year of each column, input of `load_sun_up_hours` |
| | `metrics/da`, `cda`, `udi`, `udi_lower`, `udi_upper` | Metrics in % |
| | `grid_summary.csv` | Mean, minimum, and maximum of the metrics of each grid |
| `run_pit_grid` | `results/pit/<grid>.res` | Illuminance in lux, or the selected `metric` |
| `run_daylight_factor` | `results/<grid>.res` | Daylight factor in % |
| | `grid_summary.csv` | Mean, minimum, and maximum of each grid |
| `run_annual_irradiance` | `results/total/<grid>.ill`, `results/direct/<grid>.ill` | Total and direct irradiance in W/m2 for each hour with daylight |
| | `metrics/average_irradiance`, `peak_irradiance` | Irradiance in W/m2 |
| | `metrics/cumulative_radiation` | Radiation in kWh/m2 |
| `run_cumulative_radiation` | `results/average_irradiance` | Irradiance in W/m2 |
| | `results/cumulative_radiation` | Radiation in kWh/m2 |
| `run_direct_sun_hours` | `results/cumulative/<grid>.res` | Number of hours with direct sun |
| | `results/direct_sun_hours/<grid>.ill` | 1 for each hour with direct sun, otherwise 0 |

Windows without a group are in `__static_apertures__/default`. The reading functions need the `.json` files next to the results.

`recipe_settings(reload_old=True)` keeps all files of a Radiance simulation. The next run with this setting only calculates missing files:

```python
run_annual(hbjson_file, epw_file, recipe_settings(reload_old=True))
```

Changes of the model or the parameters are not detected. Use a new `folder` for them.

## Standard Data

Constructions, schedules, and program types that are loaded by name, for example with `schedule_by_identifier("Always On")`, come from the official data of Ladybug Tools. Without a Ladybug Tools installation, they come from the Python packages installed with `elytra`.

To add your own data:

```python
configure_runtime(standards_folder=r"D:\path\to\standards")
```

The folder needs these six subfolders, which can be empty:

```text
D:\path\to\standards
├─ constructions
├─ constructionsets
├─ schedules
├─ programtypes
├─ modifiers
└─ modifiersets
```

Without this setting, your own data comes from `%APPDATA%\ladybug_tools\standards`, which Grasshopper also uses.

An HBJSON model contains its own constructions, schedules, and program types, so this setting does not affect its simulation.

## Progress Bar

Every simulation shows a progress bar. The messages of the engine appear above it. EnergyPlus counts the simulated days. A design day counts as one day:

```text
INFO:     EnergyPlus started: D:\outputs\energy\run
INFO:     EnergyPlus: Beginning Primary Simulation
INFO:     EnergyPlus: Starting Simulation at 01/01/2006 for RUN PERIOD 1
DEBUG:    EnergyPlus: Updating Shadowing Calculations, Start Date=01/31/2006
INFO:     EnergyPlus: Continuing Simulation at 01/31/2006 for RUN PERIOD 1
EnergyPlus:   8%|██▋                             | 30/365 [00:03<00:33, 10.00day/s, 01/31]
```

Radiance counts the steps of the recipe:

```text
INFO:     point_in_time_grid: ...finished running CreateOctree in 0:00:01
INFO:     point_in_time_grid: Started running PointInTimeGridRayTracingLoop...
DEBUG:    point_in_time_grid: [5/6] completed. 1 running.
point_in_time_grid:  62%|███████████████▋         | 5/8 [00:07, PointInTimeGridRayTracingLoop]
```

A recipe divides many sensors into parts. The bar then shows the finished parts of a step, for example `DirectSky 3/10`.

With measures, OpenStudio returns the messages of EnergyPlus only at the end. Until then, the bar and the log show the simulated date.

All simulation functions have these parameters:

| Parameter | Value | Effect |
| --- | --- | --- |
| `silent` | `False` (default) | Logs the messages of the engine |
| | `True` | Hides these messages. The progress bar and errors are still shown |
| `leave` | `None` (default) | Keeps the finished bar, except inside another `tqdm` bar |
| | `True` | Always keeps the finished bar |
| | `False` | Always removes the finished bar |

The environment variable `TQDM_DISABLE=1` hides all progress bars.

A failed simulation raises a `RuntimeError` with the error text of the engine.

## Log Messages

| Level | Content |
| --- | --- |
| `DEBUG` (default) | Details, and engine warnings that do not affect the results |
| `INFO` | Start, progress, and end of a simulation |
| `WARNING` | Problems that can affect the results |
| `ERROR` | Failed simulations and OpenStudio errors |

To change the level and to log your own messages:

```python
from elytra.logger import logger

logger.setLevel("INFO")
logger.info("My message")
```

These messages are hidden:

- Python warnings caused by outdated code in Ladybug Tools packages
- The OpenStudio warning about the number of design condition fields in the weather file
- The `gendaymtx` warnings about night hours in `run_direct_sun_hours`
- The path of a temporary folder in Radiance recipes

All rules are in [_warning.py](elytra/honeybee/_warning.py).

## Several Simulations

The result files have the same names in every simulation, so each simulation needs its own folder:

```python
for hbjson_file in Path("models").glob("*.hbjson"):
    files = write_hbjson_2_osm(hbjson_file, epw_file, folder=Path("outputs") / hbjson_file.stem)
    energy = run_energy_simulation(files, epw_file)
```

Without `folder`, HBJSON models with different file names already have separate folders. Several IDF or OSM files in one folder always need `folder`.

Simulations can also run at the same time, see [usage_ex_3.py](usage_ex_3.py). A Radiance simulation already uses all processor cores except one, so this only saves time for small models. `recipe_settings(workers=4)` limits it to four processes.
