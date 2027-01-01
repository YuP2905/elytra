from __future__ import annotations
from typing import (
    Tuple,
)

import logging
import re
import sys
import warnings

# 官方库和引擎的警告, 输出都在这里分级, 其他脚本只负责调用.
# 官方代码过时引起的警告: 隐藏.
# 引擎的警告: 不影响结果的是 DEBUG, 其他的是 WARNING.

# 官方代码过时引起的 Python 警告: (类型, 内容, 所在文件).
_OUTDATED_CODE = (
    # Python 3.12 起, 字符串里没有转义的反斜杠 ("\c", "\8", "\9") 会触发警告.
    (
        SyntaxWarning,
        r"invalid escape sequence",
        r".*honeybee_radiance_command[\\/]_command_util$",
    ),
    # 同上, queenbee 命令行的字符画里有 "\_".
    (
        SyntaxWarning,
        r"invalid escape sequence",
        r".*queenbee[\\/]cli[\\/]__init__$",
    ),
    # Python 3.12 弃用了 datetime.utcnow(), recipe 的 run.py 还在用它计时.
    (
        DeprecationWarning,
        r"datetime\.datetime\.utcnow\(\) is deprecated",
        r".*lbt_recipes[\\/]\w+[\\/]run$",
    ),
)


def warning_filters() -> None:
    """Hide the Python warnings that outdated code of other packages causes.

    Has to run before anything loads Honeybee. The processes of a recipe load this
    package at their start, so it also works there.

    Args:
        None.

    Returns:
        None.
    """
    program = sys.argv[0].removesuffix(".py")
    for category, message, file in _OUTDATED_CODE:
        warnings.filterwarnings(
            "ignore",
            message=message,
            category=category,
            # 直接运行的文件, 模块名是 __main__, 不是路径.
            module="__main__$" if re.match(file, program) else file,
        )


# logging 从不显示级别 0.
_HIDDEN = logging.NOTSET

# 引擎输出: (级别, 内容). 从上到下匹配, 第一条匹配的生效.
ENERGYPLUS_RULES = (
    # 模型没有定义地面温度, EnergyPlus 全年按 18 °C 计算, 影响能耗.
    (logging.WARNING, r'no "Ground Temperatures" were input'),
    # HBJSON 转 OSM 时没有写入位置 (经纬度为 0), EnergyPlus 改用天气文件的位置.
    (logging.DEBUG, r"Weather file location will be used .*object=SITE 1 \.\."),
    # 模型没有 HVAC 或水系统, 没有需要 sizing 的对象.
    (logging.DEBUG, r"ManageSizing: For a (zone|plant) sizing run, there must be"),
    # HBJSON 转 OSM 时写入了整套默认构造, 模型只用到一部分.
    (logging.DEBUG, r"nominally unused constructions in input"),
    # OpenStudio 默认写入了能源价格上涨率, 但模型没有定义能源价格.
    (logging.DEBUG, r"LifeCycleCost:UsePriceEscalation="),
    # 请求的输出变量或 meter 在模型里不存在, 例如没有锅炉, 却请求了锅炉能耗.
    (logging.DEBUG, r"Report Variables were requested but not generated"),
    (logging.DEBUG, r"Output:Meter.*: invalid Key Name="),
    (logging.DEBUG, r"Monthly Tabular Reports: Variable names not valid"),
    # IDF 和 EnergyPlus 版本不一致, _check_sim_err 已经单独给出 WARNING.
    (logging.DEBUG, r"Version: in IDF="),
    # 其他警告.
    (logging.WARNING, r"\*\* Warning \*\*"),
    # 每个模拟日期都会重复的计算步骤.
    (logging.DEBUG, r"^(Updating|Warming up)"),
    (logging.INFO, r""),
)

OPENSTUDIO_RULES = (
    # 天气文件的设计条件是新版 ASHRAE 格式 (81 个字段), OpenStudio 3.10 只支持旧版
    # (70 个字段).
    (_HIDDEN, r"Expected \d+ design condition fields rather than the \d+ fields"),
    # 例如模拟时长不足一年, 报告里的总能耗不是全年的值.
    (logging.WARNING, r"<Warn>"),
    (logging.ERROR, r"<(Error|Fatal)>"),
    # EnergyPlus 的计算过程, OpenStudio 结束后才一次输出.
    (logging.DEBUG, r""),
)

LADYBUG_RULES = (
    # 估算夏季设计日时月末默认是 31 日, 遇到 30 天的月份会改成 30 日.
    (logging.DEBUG, r"^Updated end_day from \d+ to \d+"),
    # HBJSON 转 OSM 时发现的模型问题, 例如房间没有 setpoint, 所以移除了 HVAC.
    (logging.WARNING, r""),
)

RADIANCE_RULES = (
    # direct sun hours 给全年每个小时设置了相同的太阳辐射, 夜间也有, gendaymtx 对
    # 每个夜间小时警告一次.
    (_HIDDEN, r"gendaymtx.*: warning - unusually bright at"),
    # CreateRadFolder 步骤输出的临时文件夹路径, 步骤结束后文件夹已被删除.
    (_HIDDEN, r"[\\/]CreateRadFolder-\w+$"),
    # CuPy 已安装但无法使用, 改用 CPU 计算.
    (logging.WARNING, r"^Failed to load CuPy"),
    # Radiance 程序的警告和错误, 例如 "rtrace: fatal - ...".
    (logging.WARNING, r": (warning|fatal|system|internal|consistency) - "),
    # Python 的警告和错误, 例如 "ValueError: ...".
    (logging.WARNING, r"(?i)(warning|error|exception): "),
    # 每个步骤的开始和结束.
    (logging.INFO, r"^(Started|\.\.\.finished) running "),
    (logging.DEBUG, r""),
)


def message_level(
    rules: Tuple[Tuple[int, str], ...],
    text: str,
) -> int:
    """Look up the level for a text that an engine or Ladybug Tools prints.

    Args:
        rules: Rules for the program that prints the text.
        text: Line of text.

    Returns:
        Level of the first rule that matches. The last rule matches every text.
    """
    return next(level for level, pattern in rules if re.search(pattern, text))
