"""Runtime configuration: engines, output folder, and standard data.

运行环境配置: 引擎, 输出文件夹和标准数据.
"""

from __future__ import annotations
from typing import (
    Dict,
    Optional,
    Union,
    TYPE_CHECKING,
)
if TYPE_CHECKING:
    from os import PathLike

from honeybee.config import folders as hb_folders
from honeybee_energy.config import folders as energy_folders
from honeybee_radiance.config import folders as radiance_folders
from ladybug.config import folders as lb_folders
from pathlib import Path
from importlib import import_module, reload

import os

# Contains sitecustomize.py, which every process of a recipe loads.
# 包含 sitecustomize.py, recipe 的每个进程都会加载它.
_RECIPE_PROCESS_FOLDER = Path(__file__).parent / "_recipe_process"

# Upstream reads the standard data when these modules are imported. Each module
# stands after those that it uses.
# 官方代码在导入这些模块时读取标准数据. 每个模块排在它用到的模块之后.
STANDARDS_MODULES = (
    "honeybee_energy.lib._loadtypelimits",
    "honeybee_energy.lib.scheduletypelimits",
    "honeybee_energy.lib._loadschedules",
    "honeybee_energy.lib.schedules",
    "honeybee_energy.lib._loadmaterials",
    "honeybee_energy.lib._loadconstructions",
    "honeybee_energy.lib.materials",
    "honeybee_energy.lib.constructions",
    "honeybee_energy.lib._loadconstructionsets",
    "honeybee_energy.lib.constructionsets",
    "honeybee_energy.lib._loadprogramtypes",
    "honeybee_energy.lib.programtypes",
    "honeybee_radiance.lib._loadmodifiers",
    "honeybee_radiance.lib.modifiers",
    "honeybee_radiance.lib._loadmodifiersets",
    "honeybee_radiance.lib.modifiersets",
)


def configure_runtime(
    engine_folder: Optional[Union[str, "PathLike[str]"]] = None,
    openstudio_path: Optional[Union[str, "PathLike[str]"]] = None,
    energyplus_path: Optional[Union[str, "PathLike[str]"]] = None,
    radiance_path: Optional[Union[str, "PathLike[str]"]] = None,
    simulation_folder: Optional[Union[str, "PathLike[str]"]] = None,
    standards_folder: Optional[Union[str, "PathLike[str]"]] = None,
) -> None:
    """
    Select engines, output folder, and standard data for this program.

    Everything that is not set here keeps the official default of Ladybug Tools.
    Nothing is saved to disk, so call it at the start of every program.

    设置本程序使用的引擎, 输出文件夹和标准数据. 没有设置的内容沿用 Ladybug Tools
    的官方默认值. 设置不会保存到硬盘, 所以每个程序开始时都要调用.

    Args:
        engine_folder: Folder with all engines, laid out like the Ladybug Tools
            installation (``openstudio``, ``radiance``, ``resources/measures``).
            包含所有引擎的文件夹, 结构和 Ladybug Tools 的安装文件夹相同 (``openstudio``,
            ``radiance``, ``resources/measures``).
        openstudio_path: Folder with the OpenStudio executable, usually ``bin``.
            It also selects the EnergyPlus that comes with this OpenStudio.
            OpenStudio 可执行文件所在的文件夹, 通常是 ``bin``. 同时会使用这个 OpenStudio
            自带的 EnergyPlus.
        energyplus_path: Folder with the EnergyPlus executable.
            EnergyPlus 可执行文件所在的文件夹.
        radiance_path: Radiance folder with ``bin`` and ``lib``.
            包含 ``bin`` 和 ``lib`` 的 Radiance 文件夹.
        simulation_folder: Folder for runs that do not name their own folder.
            模拟没有指定输出文件夹时使用的文件夹.
        standards_folder: Folder with your own ``constructions``,
            ``constructionsets``, ``schedules``, ``programtypes``, ``modifiers``,
            and ``modifiersets``. The data that comes with Ladybug Tools stays
            available.
            自定义标准数据的文件夹, 包含 ``constructions``, ``constructionsets``,
            ``schedules``, ``programtypes``, ``modifiers`` 和 ``modifiersets``.
            Ladybug Tools 自带的数据仍然可用.
    """
    if engine_folder is not None:
        folder = Path(engine_folder).absolute()
        # Otherwise upstream would silently use engines from other places.
        # 否则官方代码会使用其他位置的引擎, 而且没有提示.
        if not any(
            (folder / name).is_dir() for name in ("openstudio", "radiance")
        ):
            raise FileNotFoundError(
                f"No 'openstudio' or 'radiance' folder in '{engine_folder}'."
            )
        lb_folders.ladybug_tools_folder = str(folder)
        # None makes upstream search again, now in the new folder.
        # None 让官方代码重新查找, 这次在新文件夹里查找.
        energy_folders.openstudio_path = None
        energy_folders.energyplus_path = None
        energy_folders.lbt_measures_path = None
        energy_folders.honeybee_openstudio_gem_path = None
        radiance_folders.radiance_path = None

    if openstudio_path is not None:
        energy_folders.openstudio_path = str(Path(openstudio_path).absolute())
        # Upstream keeps the previous EnergyPlus; None selects the bundled one.
        # 官方代码会保留之前的 EnergyPlus, None 表示改用 OpenStudio 自带的.
        energy_folders.energyplus_path = None

    if energyplus_path is not None:
        energy_folders.energyplus_path = str(Path(energyplus_path).absolute())

    if radiance_path is not None:
        radiance_folders.radiance_path = str(Path(radiance_path).absolute())

    if simulation_folder is not None:
        hb_folders.default_simulation_folder = str(
            Path(simulation_folder).absolute()
        )

    if standards_folder is not None:
        standards = str(Path(standards_folder).absolute())
        energy_folders.standards_data_folder = standards
        radiance_folders.standards_data_folder = standards
        for name in STANDARDS_MODULES:
            reload(import_module(name))


def recipe_environment() -> Dict[str, str]:
    """Return the environment variables for the processes of a recipe.

    A recipe runs each command in a new Python process, which searches for
    Radiance again and finds the installed one. ``PYTHONPATH`` makes these
    processes load ``_recipe_process/sitecustomize.py``, which corrects this.

    返回 recipe 的进程使用的环境变量. recipe 的每条命令都在新的 Python 进程里运行,
    新进程会重新查找 Radiance, 找到的是已安装的版本. ``PYTHONPATH`` 让这些进程加载
    ``_recipe_process/sitecustomize.py``, 由它修正.

    Args:
        None.

    Returns:
        All environment variables. Those of this program stay as they are.
        全部环境变量, 本程序自己的环境变量不变.
    """
    return {
        **os.environ,
        "ELYTRA_RADIANCE_PATH": radiance_folders.radiance_path or "",
        "PYTHONPATH": os.pathsep.join(
            p
            for p in (
                str(_RECIPE_PROCESS_FOLDER),
                os.environ.get("PYTHONPATH"),
            )
            if p is not None
        ),
        # As upstream: a program that contains its own Python can set this.
        # 和官方代码相同: 自带 Python 的程序可能设置了这个变量.
        "PYTHONHOME": "",
    }
