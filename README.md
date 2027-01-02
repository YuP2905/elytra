<img src="https://raw.githubusercontent.com/YuP2905/elytra-core/main/assets/logo.svg" alt="Elytra logo" width="160" style="margin: 20px;" />

[![GitHub repository](https://img.shields.io/badge/GitHub-elytra--core-181717)](https://github.com/YuP2905/elytra-core) [![Python version](https://img.shields.io/badge/python-3.12-blue)](https://www.python.org/downloads/release/python-3120/) [![Documentation](https://img.shields.io/badge/docs-README-brightgreen)](#installation)

`elytra` is a Python toolkit for batch building performance simulations. It runs [Honeybee Energy](https://github.com/ladybug-tools/honeybee-energy) and [Honeybee Radiance](https://github.com/ladybug-tools/honeybee-radiance) workflows outside Rhino and Grasshopper.

## Features

- **Energy simulation**: Run OpenStudio and EnergyPlus simulations. Read SQL, RDD, and ZSZ files and HTML reports.
- **Daylight simulation**: Use Radiance to calculate annual and point-in-time illuminance, daylight factor, irradiance, cumulative radiation, and direct sun hours.
- **Daylight metrics**: Calculate DA, cDA, UDI, ASE, and sDA from annual illuminance matrices.
- **Batch simulation**: Run parametric studies or use `elytra` as a simulation backend for optimization and machine learning.

`elytra` works with existing HBJSON models. It does not create models. HBJSON files can come from Grasshopper, the [Honeybee Python SDK](https://github.com/ladybug-tools/honeybee-core), or any modeling tool compatible with the [Honeybee Schema](https://github.com/ladybug-tools/honeybee-schema).

## Ladybug Tools and Dependency Versions

[Ladybug Tools](https://github.com/ladybug-tools) provides Grasshopper components and the Python libraries behind them. `elytra` uses these libraries directly, without the Grasshopper components.

`elytra` follows the engine versions in official Ladybug Tools releases and adopts upstream Python dependency updates for those engines.

### Simulation Engines

The recommended engine versions match the [Ladybug Tools 1.10.0 release](https://github.com/ladybug-tools/lbt-grasshopper/releases/tag/v1.10.0).

| Simulation engine | Recommended version |
| --- | --- |
| OpenStudio CLI | [3.10.0](https://github.com/NatLabRockies/OpenStudio/releases/tag/v3.10.0) |
| EnergyPlus | [25.1.0](https://github.com/NatLabRockies/EnergyPlus/releases/tag/v25.1.0) (*bundled with OpenStudio*) |
| Radiance | [5.4 (2023-11-05 LBNL)](https://github.com/LBNL-ETA/Radiance/releases/tag/rad5R4) |

[Official engine compatibility matrix](https://github.com/ladybug-tools/lbt-grasshopper/wiki/1.4-Compatibility-Matrix)

### Python Dependencies

`elytra` uses the Python library versions from [lbt-grasshopper 1.10.51](https://github.com/ladybug-tools/lbt-grasshopper/tree/v1.10.51), the last plugin version to use the engines from the 1.10.0 release.

The table pairs the official Grasshopper component packages with the Python libraries shared by the plugin and `elytra`.

| Function | Official Grasshopper component package | Underlying Python libraries |
| --- | --- | --- |
| Ladybug | [ladybug-grasshopper 1.72.5](https://github.com/ladybug-tools/ladybug-grasshopper/tree/v1.72.5) | [ladybug-core 0.44.54](https://github.com/ladybug-tools/ladybug/tree/v0.44.54)<br>[ladybug-geometry 1.35.2](https://github.com/ladybug-tools/ladybug-geometry/tree/v1.35.2)<br>[ladybug-comfort 0.19.3](https://github.com/ladybug-tools/ladybug-comfort/tree/v0.19.3) |
| Honeybee | [honeybee-grasshopper-core 1.44.3](https://github.com/ladybug-tools/honeybee-grasshopper-core/tree/v1.44.3) | [honeybee-core 1.64.62](https://github.com/ladybug-tools/honeybee-core/tree/v1.64.62) |
| Energy | [honeybee-grasshopper-energy 1.61.4](https://github.com/ladybug-tools/honeybee-grasshopper-energy/tree/v1.61.4) | [honeybee-energy 1.123.14](https://github.com/ladybug-tools/honeybee-energy/tree/v1.123.14)<br>[honeybee-openstudio 0.5.7](https://github.com/ladybug-tools/honeybee-openstudio/tree/v0.5.7)<br>[openstudio 3.10.0](https://github.com/ladybug-tools/honeybee-openstudio/blob/v0.5.7/requirements.txt) |
| Daylight | [honeybee-grasshopper-radiance 1.38.7](https://github.com/ladybug-tools/honeybee-grasshopper-radiance/tree/v1.38.7) | [honeybee-radiance 1.66.282](https://github.com/ladybug-tools/honeybee-radiance/tree/v1.66.282)<br>[honeybee-radiance-command 1.23.0](https://github.com/ladybug-tools/honeybee-radiance-command/tree/v1.23.0)<br>[honeybee-radiance-postprocess 0.5.8](https://github.com/ladybug-tools/honeybee-radiance-postprocess/tree/v0.5.8)<br>[lbt-recipes 0.28.8](https://github.com/ladybug-tools/lbt-recipes/tree/v0.28.8) |

- Official dependency lists:

    - [Grasshopper components dependencies](https://github.com/ladybug-tools/lbt-grasshopper/blob/v1.10.51/requirements.txt)
    - [Official Python dependencies](https://github.com/ladybug-tools/lbt-grasshopper/blob/v1.10.51/dev-requirements.txt)
        - [lbt-dragonfly](https://github.com/ladybug-tools/lbt-dragonfly/blob/v0.13.199/requirements.txt)
        - [lbt-honeybee](https://github.com/ladybug-tools/lbt-honeybee/blob/v0.9.437/requirements.txt)
        - [lbt-ladybug](https://github.com/ladybug-tools/lbt-ladybug/blob/v0.27.198/requirements.txt)

- **[Project dependencies](https://github.com/YuP2905/elytra-core/blob/main/pyproject.toml)**

## Installation

`elytra` currently supports Windows. Future Linux support is planned.

Install the latest release from [PyPI](https://pypi.org/project/elytra-core/) with Python 3.12:

```cmd
pip install elytra-core
```

For projects managed with `uv`:

```cmd
uv add elytra-core
```

To install the development version from [GitHub](https://github.com/YuP2905/elytra-core) instead:

```cmd
pip install git+https://github.com/YuP2905/elytra-core.git
```

For projects managed with `uv`:

```cmd
uv add git+https://github.com/YuP2905/elytra-core.git
```

**Note: These commands install `elytra` and its Python dependencies only. They do not install the simulation engines.**

## Runtime Modes

### Mode 1: Ladybug Tools / Pollination

Recommended on Windows.

The [Ladybug Tools Grasshopper plugin](https://github.com/ladybug-tools/lbt-grasshopper) does not include simulation engines. The [Pollination installer](https://github.com/ladybug-tools/lbt-grasshopper/wiki) installs the plugin together with compatible versions of OpenStudio, EnergyPlus, and Radiance.

Default installation folder on Windows:

```text
%ProgramFiles%\ladybug_tools
```

`elytra` detects these engines automatically. No manual configuration is required.

### Mode 2: Configure the Engines Manually

Install [OpenStudio 3.10.0](https://github.com/NatLabRockies/OpenStudio/releases/tag/v3.10.0) and [Radiance 5.4](https://github.com/LBNL-ETA/Radiance/releases/tag/rad5R4) separately. Neither the Grasshopper plugin nor Pollination is required.

Set the engine paths at the start of your program:

```python
from elytra.honeybee.core import configure_runtime

configure_runtime(
    openstudio_path="path/to/openstudio/bin",
    radiance_path="path/to/radiance",
)
```

If the `openstudio` and `radiance` folders share a parent folder, specify the parent folder instead:

```python
configure_runtime("path/to/engines")
```

These settings apply only to the current program. They do not affect Grasshopper or other programs.

### Mode 3: Read Existing Simulation Results Only

You can read energy and daylight simulation results from other environments and calculate metrics without installing any simulation engines.

## Examples

| File | Description |
| --- | --- |
| [usage_ex_1.py](https://github.com/YuP2905/elytra-core/blob/main/usage_ex_1.py) | Mode 1: Run energy and point-in-time daylight simulations |
| [usage_ex_2.py](https://github.com/YuP2905/elytra-core/blob/main/usage_ex_2.py) | Mode 2: Run an energy simulation and read hourly illuminance from an annual daylight simulation |
| [usage_ex_3.py](https://github.com/YuP2905/elytra-core/blob/main/usage_ex_3.py) | Run a batch of simulations for different building orientations and log the results |
| [usage_ex_4.py](https://github.com/YuP2905/elytra-core/blob/main/usage_ex_4.py) | Plot hourly temperatures and map daylight factors with [ladybug-display](https://github.com/ladybug-tools/ladybug-display) |

[Example models](https://github.com/YuP2905/elytra-core/tree/main/example/model) | [Weather files](https://github.com/YuP2905/elytra-core/tree/main/example/weather)

## Simulation Results

- Each simulation function returns the paths to its result files.
- Use `folder` to set the output folder. For HBJSON models, the default is `%USERPROFILE%\simulation\<model>`.
- Use a separate output folder for each simulation. Rerunning a simulation overwrites its previous results.
- `elytra` deletes intermediate files after a successful simulation and keeps all files if the simulation fails.
