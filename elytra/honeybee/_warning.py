from __future__ import annotations
from typing import (
    Tuple,
)

import logging
import re
import sys
import warnings

# Levels of all warnings and messages of the official packages and the engines. The
# other scripts only call this module.
# Warnings of outdated official code: hidden.
# Warnings of an engine: DEBUG if they do not change the results, otherwise WARNING.
# 官方库和引擎的警告, 输出都在这里分级, 其他脚本只负责调用.
# 官方代码过时引起的警告: 隐藏.
# 引擎的警告: 不影响结果的是 DEBUG, 其他的是 WARNING.

# Python warnings of outdated official code: (category, message, file).
# 官方代码过时引起的 Python 警告: (类型, 内容, 所在文件).
_OUTDATED_CODE = (
    # Since Python 3.12, a backslash that is not an escape ("\c", "\8", "\9") causes a
    # warning.
    # Python 3.12 起, 字符串里没有转义的反斜杠 ("\c", "\8", "\9") 会触发警告.
    (
        SyntaxWarning,
        r"invalid escape sequence",
        r".*honeybee_radiance_command[\\/]_command_util$",
    ),
    # The same, for "\_" in the character art of the queenbee command line.
    # 同上, queenbee 命令行的字符画里有 "\_".
    (
        SyntaxWarning,
        r"invalid escape sequence",
        r".*queenbee[\\/]cli[\\/]__init__$",
    ),
    # Python 3.12 deprecated datetime.utcnow(), which run.py of a recipe still uses to
    # measure time.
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

    隐藏其他库的过时代码引起的 Python 警告. 必须在加载 Honeybee 之前运行.
    recipe 的进程启动时会加载本项目, 所以在那里同样有效.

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
            # The module name of a file that runs directly is __main__, not its path.
            # 直接运行的文件, 模块名是 __main__, 不是路径.
            module="__main__$" if re.match(file, program) else file,
        )


# logging never shows level 0.
# logging 从不显示级别 0.
_HIDDEN = logging.NOTSET

# Output of the engines: (level, text). The first rule that matches from the top
# applies.
# 引擎输出: (级别, 内容). 从上到下匹配, 第一条匹配的生效.
ENERGYPLUS_RULES = (
    # The model has no ground temperatures. EnergyPlus uses 18 °C all year, which
    # changes the energy use.
    # 模型没有定义地面温度, EnergyPlus 全年按 18 °C 计算, 影响能耗.
    (logging.WARNING, r'no "Ground Temperatures" were input'),
    # HBJSON to OSM does not write the location (it is 0, 0), so EnergyPlus uses that of
    # the weather file.
    # HBJSON 转 OSM 时没有写入位置 (经纬度为 0), EnergyPlus 改用天气文件的位置.
    (logging.DEBUG, r"Weather file location will be used .*object=SITE 1 \.\."),
    # The model has no HVAC or water systems, so there is nothing to size.
    # 模型没有 HVAC 或水系统, 没有需要 sizing 的对象.
    (logging.DEBUG, r"ManageSizing: For a (zone|plant) sizing run, there must be"),
    # HBJSON to OSM writes all default constructions, and the model only uses some of
    # them.
    # HBJSON 转 OSM 时写入了整套默认构造, 模型只用到一部分.
    (logging.DEBUG, r"nominally unused constructions in input"),
    # OpenStudio writes a price escalation by default, but the model has no energy
    # prices.
    # OpenStudio 默认写入了能源价格上涨率, 但模型没有定义能源价格.
    (logging.DEBUG, r"LifeCycleCost:UsePriceEscalation="),
    # The model does not have a requested output or meter, such as the energy use of a
    # boiler without a boiler.
    # 请求的输出变量或 meter 在模型里不存在, 例如没有锅炉, 却请求了锅炉能耗.
    (logging.DEBUG, r"Report Variables were requested but not generated"),
    (logging.DEBUG, r"Output:Meter.*: invalid Key Name="),
    (logging.DEBUG, r"Monthly Tabular Reports: Variable names not valid"),
    # The versions of the IDF and EnergyPlus differ. _check_sim_err already gives a
    # WARNING.
    # IDF 和 EnergyPlus 版本不一致, _check_sim_err 已经单独给出 WARNING.
    (logging.DEBUG, r"Version: in IDF="),
    # All other warnings.
    # 其他警告.
    (logging.WARNING, r"\*\* Warning \*\*"),
    # Calculation steps that repeat for every simulated day.
    # 每个模拟日期都会重复的计算步骤.
    (logging.DEBUG, r"^(Updating|Warming up)"),
    (logging.INFO, r""),
)

OPENSTUDIO_RULES = (
    # The design conditions of the weather file have the new ASHRAE format (81 fields),
    # but OpenStudio 3.10 only supports the old one (70 fields).
    # 天气文件的设计条件是新版 ASHRAE 格式 (81 个字段), OpenStudio 3.10 只支持旧版
    # (70 个字段).
    (_HIDDEN, r"Expected \d+ design condition fields rather than the \d+ fields"),
    # Such as a simulation of less than a year: the total energy use in the report is
    # not that of a year.
    # 例如模拟时长不足一年, 报告里的总能耗不是全年的值.
    (logging.WARNING, r"<Warn>"),
    (logging.ERROR, r"<(Error|Fatal)>"),
    # Progress of EnergyPlus, which OpenStudio prints only at the end.
    # EnergyPlus 的计算过程, OpenStudio 结束后才一次输出.
    (logging.DEBUG, r""),
)

LADYBUG_RULES = (
    # When a summer design day is estimated, a month ends on day 31 by default. For a
    # month with 30 days, this becomes day 30.
    # 估算夏季设计日时月末默认是 31 日, 遇到 30 天的月份会改成 30 日.
    (logging.DEBUG, r"^Updated end_day from \d+ to \d+"),
    # Problems of the model that HBJSON to OSM finds, such as a room without a setpoint,
    # so that its HVAC is removed.
    # HBJSON 转 OSM 时发现的模型问题, 例如房间没有 setpoint, 所以移除了 HVAC.
    (logging.WARNING, r""),
)

RADIANCE_RULES = (
    # Direct sun hours sets the same solar radiation for every hour of the year, also at
    # night. gendaymtx warns once for every hour of the night.
    # direct sun hours 给全年每个小时设置了相同的太阳辐射, 夜间也有, gendaymtx 对
    # 每个夜间小时警告一次.
    (_HIDDEN, r"gendaymtx.*: warning - unusually bright at"),
    # Path of the temporary folder that the step CreateRadFolder prints. The folder is
    # deleted when the step ends.
    # CreateRadFolder 步骤输出的临时文件夹路径, 步骤结束后文件夹已被删除.
    (_HIDDEN, r"[\\/]CreateRadFolder-\w+$"),
    # CuPy is installed but does not work, so the CPU calculates.
    # CuPy 已安装但无法使用, 改用 CPU 计算.
    (logging.WARNING, r"^Failed to load CuPy"),
    # Warnings and errors of the Radiance programs, such as "rtrace: fatal - ...".
    # Radiance 程序的警告和错误, 例如 "rtrace: fatal - ...".
    (logging.WARNING, r": (warning|fatal|system|internal|consistency) - "),
    # Warnings and errors of Python, such as "ValueError: ...".
    # Python 的警告和错误, 例如 "ValueError: ...".
    (logging.WARNING, r"(?i)(warning|error|exception): "),
    # Start and end of every step.
    # 每个步骤的开始和结束.
    (logging.INFO, r"^(Started|\.\.\.finished) running "),
    (logging.DEBUG, r""),
)


def message_level(
    rules: Tuple[Tuple[int, str], ...],
    text: str,
) -> int:
    """Look up the level for a text that an engine or Ladybug Tools prints.

    查找引擎或 Ladybug Tools 输出的文字对应的日志级别.

    Args:
        rules: Rules for the program that prints the text.
            输出这行文字的程序对应的规则.
        text: Line of text.
            一行文字.

    Returns:
        Level of the first rule that matches. The last rule matches every text.
        第一条匹配的规则的级别. 最后一条规则匹配所有文字.
    """
    return next(level for level, pattern in rules if re.search(pattern, text))
