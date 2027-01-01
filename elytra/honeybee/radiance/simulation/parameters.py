"""Run settings and Radiance parameters of a recipe.

recipe 的运行设置和 Radiance 参数.
"""

from __future__ import annotations

from typing import (
    Optional,
    TYPE_CHECKING,
)
if TYPE_CHECKING:
    from os import PathLike
    from ..typing import (
        DetailLevel,
        RecipeType,
    )

from honeybee_radiance_command.options.rfluxmtx import RfluxmtxOptions
from honeybee_radiance_command.options.rpict import RpictOptions
from honeybee_radiance_command.options.rtrace import RtraceOptions
from lbt_recipes.settings import RecipeSettings
from pathlib import Path

from ..utils import option_values
from ..config import (
    DETAIL_LEVELS,
    RADIANCE_OPTION_MAP,
    RECIPE_TYPES,
)


def recipe_settings(
    folder: Optional["PathLike[str]"] = None,
    workers: Optional[int] = None,
    reload_old: bool = False,
    debug_folder: Optional["PathLike[str]"] = None,
) -> RecipeSettings:
    """Create lbt-recipes run settings.

    创建 lbt-recipes 的运行设置.

    Args:
        folder: Recipe project folder.
            recipe 的项目文件夹.
        workers: Number of worker processes.
            并行进程数.
        reload_old: Reuse a previous recipe run when possible. Without it, only the
            results of a run stay, so the previous run also needs this setting.
            是否沿用上次运行已经完成的步骤. 不启用时只保留结果文件,
            所以上次运行也要启用.
        debug_folder: Optional folder in which the steps run. If a step fails, its
            files stay there.
            可选, 各步骤运行时使用的文件夹. 步骤失败时, 它的文件会留在这里.

    Returns:
        Recipe settings used by lbt-recipes.
        lbt-recipes 使用的设置.
    """
    return RecipeSettings(
        str(Path(folder)) if folder is not None else None,
        workers,
        reload_old,
        # report_out is off, because this project shows the text of the recipe itself.
        # 关闭 report_out, 因为本项目自己显示 recipe 的输出.
        False,
        debug_folder=str(Path(debug_folder)) if debug_folder is not None else None,
    )


def radiance_parameter(
    recipe_type: "RecipeType",
    detail_level: "DetailLevel" = "low",
    additional_par: Optional[str] = None,
) -> str:
    """Create a Radiance parameter string for a recipe type.

    为一种 recipe 生成 Radiance 参数字符串.

    Args:
        recipe_type: Radiance command family used by the recipe.
            recipe 类型, 决定使用哪一组 Radiance 参数.
        detail_level: Preset detail level.
            预设的精度.
        additional_par: Extra Radiance command parameters, which replace the preset
            ones.
            额外的 Radiance 参数, 会替换预设值.

    Returns:
        Radiance command parameter string.
        Radiance 参数字符串.
    """
    command_name = RECIPE_TYPES[recipe_type.lower()]
    detail = DETAIL_LEVELS[detail_level.lower()]
    values = option_values(
        RADIANCE_OPTION_MAP[command_name],
        detail,
    )

    if command_name == "rtrace":
        option = RtraceOptions()
    elif command_name == "rpict":
        option = RpictOptions()
    else:
        option = RfluxmtxOptions()

    for option_name, option_value in values.items():
        setattr(
            option,
            option_name,
            option_value,
        )

    if additional_par is not None:
        option.update_from_string(additional_par)

    return option.to_radiance()
