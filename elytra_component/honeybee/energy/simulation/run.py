"""Translate a Honeybee model, and run OpenStudio and EnergyPlus.

转换 Honeybee 模型, 并运行 OpenStudio 和 EnergyPlus.
"""

from __future__ import annotations
from typing import (
    Callable,
    Generator,
    List,
    NoReturn,
    Tuple,
    Dict,
    Union,
    Optional,
    Sequence,
    cast,
    TYPE_CHECKING,
)
if TYPE_CHECKING:
    from honeybee_energy.measure import Measure
    from os import PathLike
    from ..typing import (
        SimulationFiles,
        EnergySimulationResult,
        RunIDFResult,
        RunOSWResult,
        RunOSMResult,
    )

from honeybee.model import Model
from honeybee_energy.result.err import Err
from honeybee_energy.run import (
    to_openstudio_sim_folder,
    output_energyplus_files,
    prepare_idf_for_simulation,
)
from honeybee_energy.simulation.parameter import SimulationParameter
from ladybug.epw import EPW
from ladybug.stat import STAT
from pathlib import Path
from contextlib import contextmanager, redirect_stdout, suppress
from datetime import datetime, timedelta
from io import StringIO
from tempfile import TemporaryDirectory
from textwrap import shorten
from threading import RLock
from tqdm import tqdm

from honeybee.config import folders as hb_folders
from honeybee_energy.config import folders as energy_folders
from ....logger import logger
from ..._warning import (
    ENERGYPLUS_RULES,
    LADYBUG_RULES,
    OPENSTUDIO_RULES,
    message_level,
)
from ...core.engine import delete_paths, run_engine

import re
import json
import shutil
import openstudio

# Guards sys.stdout and the logger of the OpenStudio SDK, which all threads share.
# It is an RLock, so that a function that holds it can call another one.
# 保护所有线程共用的 sys.stdout 和 OpenStudio SDK 的 logger. 使用 RLock,
# 这样持有锁的函数可以调用另一个也加锁的函数.
_UPSTREAM_LOCK = RLock()

# EnergyPlus prints the date at the beginning of a period and then every 30 days. Only
# the date of a run period has a year.
# EnergyPlus 在每个时段开始时输出日期, 之后每 30 天输出一次.
# 只有 RunPeriod 的日期带年份.
_SIMULATED_DATE = re.compile(
    r"(Starting|Continuing) Simulation at (\d\d)/(\d\d)(?:/(\d{4}))? for"
)
# The result file contains it for every hour: 2, day of the period, month, day.
# 结果文件里每小时都有日期: 2, 时段的第几天, 月, 日.
_RESULT_DATE = re.compile(rb"\n2, *(\d+), *(\d+), *(\d+),")

# Separates the model in an IDF file from the strings that a user adds. The next
# run replaces everything below it, so that the strings do not pile up.
# 在 IDF 文件里分隔模型和用户添加的文本. 下次运行会替换它下面的全部内容, 避免越加越多.
_ADDED_TEXT_HEADING = b"\n! Added by elytra-component, the next run replaces it.\n"

# EnergyPlus writes these files in every run, but nobody needs them: the values in the
# .eso and .mtr files are also in the SQL file, and the others are notes for developers.
# EnergyPlus 每次都会写这些文件, 但用不到: .eso 和 .mtr 里的数值在 SQL 文件里也有,
# 其他是给开发者看的记录.
_ENERGYPLUS_FILES = (
    "eplusout.audit",
    "eplusout.bnd",
    "eplusout.end",
    "eplusout.eso",
    "eplusout.mtd",
    "eplusout.mtr",
    "eplusout.shd",
    "sqlite.err",
)
# OpenStudio writes these files for a server that runs many models.
# OpenStudio 写这些文件是给批量运行模型的服务器用的.
_OPENSTUDIO_FILES = (
    "data_point.zip",
    "data_point_out.json",
    "finished.job",
    "measure_attributes.json",
    "run.log",
    "started.job",
    "stdout-energyplus",
)


def _simulated_periods(
    idf_file: Path,
) -> List[List[str]]:
    """Find the periods that EnergyPlus simulates.

    These are design days, days of the weather file, and run periods. There is none if
    EnergyPlus only sizes the HVAC systems.

    找出 EnergyPlus 会模拟的所有时段. 包括设计日, 天气文件里的日期和 RunPeriod.
    如果 EnergyPlus 只计算设备容量, 则没有时段.

    Args:
        idf_file: IDF file.
            IDF 文件.

    Returns:
        Begin month, begin day, begin year, end month, end day, and end year of each
        period, in the order of the simulation. A year can be empty.
        每个时段的开始月, 日, 年和结束月, 日, 年, 按模拟顺序排列. 年可以为空.
    """
    objects: Dict[str, List[List[str]]] = {
        "simulationcontrol": [],
        "sizingperiod:designday": [],
        "sizingperiod:weatherfiledays": [],
        "sizingperiod:weatherfileconditiontype": [],
        "runperiod": [],
    }
    text = re.sub(r"!.*", "", idf_file.read_text(encoding="utf-8", errors="replace"))
    for idf_object in text.split(";"):
        name, _, fields = idf_object.partition(",")
        name = name.strip().lower()
        if name in objects:
            # The last fields of an object can be missing.
            # 对象末尾的字段可以省略.
            values = [field.strip() for field in fields.split(",")]
            objects[name].append(values + [""] * 7)

    # EnergyPlus simulates both kinds of periods unless one of these fields says no.
    # 除非这两个字段写着 no, 否则 EnergyPlus 两类时段都会模拟.
    control = (objects["simulationcontrol"] or [[""] * 7])[0]
    periods: List[List[str]] = []
    if control[3].lower() != "no":
        periods += [
            [month, day, "", month, day, ""]
            for _, month, day, *_ in objects["sizingperiod:designday"]
        ]
        periods += [
            [begin_month, begin_day, "", end_month, end_day, ""]
            for _, begin_month, begin_day, end_month, end_day, *_ in objects[
                "sizingperiod:weatherfiledays"
            ]
        ]
        # This is one week, and the weather file contains its dates.
        # 这是一周, 具体日期在天气文件里.
        periods += [
            ["1", "1", "", "1", "7", ""]
            for _ in objects["sizingperiod:weatherfileconditiontype"]
        ]
    if control[4].lower() != "no":
        periods += [fields[1:7] for fields in objects["runperiod"]]
    return periods


def _day_count(
    period: Sequence[str],
    first_date: Optional[datetime] = None,
) -> int:
    """Count the days of a simulated period.

    计算一个模拟时段的天数.

    Args:
        period: Dates from ``_simulated_periods``.
            ``_simulated_periods`` 返回的日期.
        first_date: First simulated day, if EnergyPlus has already printed it.
            Otherwise, it comes from the IDF file, which can be without a year.
            EnergyPlus 已经输出的第一个模拟日. 没有时使用 IDF 文件里的日期,
            其中可能没有年份.

    Returns:
        Number of days, or 1 if one of the dates does not exist.
        天数, 日期不存在时为 1.
    """
    days = 1
    try:
        begin_month, begin_day, begin_year, end_month, end_day, end_year = (
            int(float(number or 0)) for number in period
        )
        # Like EnergyPlus, use a year of 365 days if the file has none.
        # 和 EnergyPlus 相同, 文件里没有年份时使用有 365 天的年份.
        date = first_date or datetime(begin_year or 2017, begin_month, begin_day)
        # Without a year, EnergyPlus stops at the first such day. For 29 February,
        # that is in the next leap year.
        # 没有年份时, EnergyPlus 停在第一个符合的日期. 对于 2 月 29 日, 就是下一个闰年.
        while (date.month, date.day) != (end_month, end_day) or date.year < end_year:
            date += timedelta(days=1)
            days += 1
    except (ValueError, OverflowError):
        return 1
    return days


def _energyplus_progress(
    periods: List[List[str]],
) -> Callable[["tqdm[NoReturn]", str], Tuple[int, str]]:
    """Create the function that follows the simulated days of EnergyPlus.

    创建跟踪 EnergyPlus 模拟日期的函数.

    Args:
        periods: Dates from ``_simulated_periods``.
            ``_simulated_periods`` 返回的日期.

    Returns:
        Function that updates a progress bar for a line that EnergyPlus prints. It
        returns the level and the text of the message for the log.
        根据 EnergyPlus 的一行输出更新进度条的函数, 返回日志级别和日志内容.
    """
    days = [_day_count(period) for period in periods]
    index = -1
    first_date: Optional[datetime] = None

    def read_line(bar: "tqdm[NoReturn]", line: str) -> Tuple[int, str]:
        nonlocal index, first_date

        level = message_level(ENERGYPLUS_RULES, line)
        # Several of these lines follow every date, which stays in the bar.
        # 每个日期后面都有几行这样的输出, 进度条继续显示日期.
        if line.startswith("Updating"):
            return level, line

        simulated_date = _SIMULATED_DATE.match(line)
        if simulated_date is None:
            bar.set_postfix_str(
                shorten(line, 30, placeholder="..."),
                refresh=False,
            )
            return level, line

        step, month, day, year = simulated_date.groups()
        # Without a year, use one that has every date.
        # 没有年份时, 使用一个包含所有日期的年份.
        date = datetime(int(year or 2016), int(month), int(day))
        if first_date is None or step == "Starting":
            index += 1
            first_date = date
            if year is not None and index < len(periods):
                # Only now it is known whether the run period has a 29 February.
                # 到这里才知道 RunPeriod 是否包含 2 月 29 日.
                days[index] = _day_count(periods[index], date)
                bar.total = sum(days)

        done = sum(days[:index]) + (date - first_date).days
        bar.n = max(bar.n, min(done, (bar.total or 1) - 1))
        bar.set_postfix_str(f"{date:%m/%d}", refresh=False)
        return level, line

    return read_line


def _result_progress(
    run_folder: Path,
) -> Callable[["tqdm[NoReturn]"], Optional[str]]:
    """Create the function that follows EnergyPlus when OpenStudio runs it.

    OpenStudio keeps the text of EnergyPlus until the end, but the result file grows
    while EnergyPlus runs.

    创建跟踪函数, 用于由 OpenStudio 运行的 EnergyPlus. OpenStudio 在结束后才输出
    EnergyPlus 的文字, 但结果文件在运行期间会不断变大.

    Args:
        run_folder: Folder in which OpenStudio runs EnergyPlus.
            OpenStudio 运行 EnergyPlus 的文件夹.

    Returns:
        Function that updates a progress bar. It returns a message for the log every
        30 simulated days.
        更新进度条的函数, 每模拟 30 天返回一条日志.
    """
    result_file = run_folder / "eplusout.eso"
    # OpenStudio creates this file when in.idf is complete and EnergyPlus starts.
    # in.idf 写完, EnergyPlus 启动时, OpenStudio 才会创建这个文件.
    text_file = run_folder / "stdout-energyplus"
    # Those of a previous run would fill the bar at once.
    # 上次运行留下的文件会让进度条立即变满.
    for file in (result_file, text_file):
        file.unlink(missing_ok=True)

    days: Optional[List[int]] = None
    position = 0
    index = -2
    last_done = 0

    def follow(bar: "tqdm[NoReturn]") -> Optional[str]:
        nonlocal days, position, index, last_done

        if days is None:
            if not text_file.is_file() and not result_file.is_file():
                return None
            days = [
                _day_count(period)
                for period in _simulated_periods(run_folder / "in.idf")
            ]
            bar.total = sum(days) or 1
        if not result_file.is_file():
            return None

        with result_file.open("rb") as file:
            file.seek(position)
            text = file.read()
        # The last line can be incomplete, so the next call reads it again.
        # 最后一行可能不完整, 下次调用时再读.
        text = text[:max(text.rfind(b"\n"), 0)]
        position += len(text)

        # Every period begins with such a line, and the list of the columns at the top
        # of the file also has one.
        # 每个时段都以这样一行开始, 文件开头的列说明里也有一行.
        begin = text.rfind(b"\n1,")
        if begin >= 0:
            index += text.count(b"\n1,")
            text = text[begin:]
        date = _RESULT_DATE.match(text, max(text.rfind(b"\n2,"), 0))
        if date is None:
            return None

        count, month, day = map(int, date.groups())
        done = sum(days[:max(index, 0)]) + count
        is_next_month = done // 30 > last_done // 30
        last_done = done
        bar.n = max(bar.n, min(done, bar.total or 1) - 1)
        bar.set_postfix_str(f"{month:02}/{day:02}", refresh=False)
        return f"Simulation at {month:02}/{day:02}" if is_next_month else None

    return follow


def _added_text(
    add_str: Optional[Sequence[Optional[str]]],
) -> str:
    """Join the IDF strings that a user adds to a model.

    合并用户加到模型里的 IDF 文本.

    Args:
        add_str: Optional IDF strings. Items that are ``None`` are left out.
            可选的 IDF 文本, 忽略其中的 ``None``.

    Returns:
        Text for the end of the IDF file. It can be empty.
        加在 IDF 文件末尾的文本, 可以为空.
    """
    return "\n".join(text for text in add_str or () if text is not None)


def _write_idf(
    source: Path,
    target: Path,
    add_str: Optional[Sequence[Optional[str]]],
) -> None:
    """Write an IDF file with the strings that a user adds.

    写入 IDF 文件, 并加上用户添加的文本.

    Args:
        source: IDF file. Strings that a previous run added to it are left out.
            IDF 文件, 忽略上次运行添加的文本.
        target: File to write. It can be the same file.
            要写入的文件, 可以是同一个文件.
        add_str: Optional IDF strings.
            可选的 IDF 文本.

    Returns:
        None.
    """
    model = source.read_bytes().partition(_ADDED_TEXT_HEADING)[0]
    text = _added_text(add_str)
    target.write_bytes(model + _ADDED_TEXT_HEADING + text.encode() if text else model)


def _result_files(
    folder: Path,
) -> Tuple[
    Optional[str], Optional[str], Optional[str], Optional[str], Optional[str]
]:
    """Find the results of EnergyPlus and delete the files that nobody needs.

    找出 EnergyPlus 的结果文件, 并删除不需要的文件.

    Args:
        folder: Folder in which EnergyPlus has finished.
            EnergyPlus 已经运行结束的文件夹.

    Returns:
        SQL, ZSZ, RDD, HTML, and ERR result files.
        SQL, ZSZ, RDD, HTML 和 ERR 结果文件.
    """
    files = output_energyplus_files(str(folder))
    # Without the SQL file, the values are only in the files to delete.
    # 没有 SQL 文件时, 数值只存在于要删除的文件里.
    if files[0] is not None:
        delete_paths(folder / name for name in _ENERGYPLUS_FILES)
    return files


def _run_idf(
    idf_path: Path,
    epw_path: Path,
    silent: bool,
    leave: Optional[bool],
) -> Tuple[
    Optional[str], Optional[str], Optional[str], Optional[str], Optional[str]
]:
    """Run EnergyPlus in the folder of an IDF file.

    在 IDF 文件所在的文件夹里运行 EnergyPlus.

    Args:
        idf_path: IDF file. It is renamed to ``in.idf``.
            IDF 文件, 会重命名为 ``in.idf``.
        epw_path: EPW weather file.
            EPW 天气文件.
        silent: Whether to hide the log messages. The progress bar stays.
            是否隐藏日志, 进度条仍然显示.
        leave: Whether the finished progress bar stays.
            完成后是否保留进度条.

    Returns:
        SQL, ZSZ, RDD, HTML, and ERR result files.
        SQL, ZSZ, RDD, HTML 和 ERR 结果文件.
    """
    folder = Path(
        prepare_idf_for_simulation(str(idf_path.absolute()), str(epw_path))
    )

    periods = _simulated_periods(folder / "in.idf")

    # EnergyPlus also reads the .stat file next to the weather file and fails if
    # it comes from another source. Next to a copy, there is none.
    # EnergyPlus 还会读取天气文件旁边的 .stat 文件, 如果它来自其他来源就会失败.
    # 副本旁边没有这个文件.
    with TemporaryDirectory(
        dir=folder,
        ignore_cleanup_errors=True,
    ) as weather_folder:
        failure = run_engine(
            "EnergyPlus",
            [
                cast(str, energy_folders.energyplus_exe),
                "-i",
                cast(str, energy_folders.energyplus_idd_path),
                "-w",
                str(shutil.copy(epw_path, weather_folder)),
                "-x",
            ],
            folder,
            "day" if len(periods) > 0 else None,
            _energyplus_progress(periods),
            total=sum(map(_day_count, periods)) or 1,
            silent=silent,
            leave=leave,
        )

    if failure is not None:
        _check_sim_err(folder / "eplusout.err", silent)
        raise RuntimeError(f"EnergyPlus failed in '{folder}':\n{failure}")

    return _result_files(folder)


def _run_osw(
    osw_path: Path,
    silent: bool,
    leave: Optional[bool],
    *,
    measures_only: bool = True,
) -> Tuple[Optional[str], Optional[str]]:
    """Run an OpenStudio workflow in the folder of its OSW file.

    在 OSW 文件所在的文件夹里运行 OpenStudio 工作流.

    Args:
        osw_path: OpenStudio workflow file.
            OpenStudio 工作流文件 (OSW).
        silent: Whether to hide the log messages. The progress bar stays.
            是否隐藏日志, 进度条仍然显示.
        leave: Whether the finished progress bar stays.
            完成后是否保留进度条.
        measures_only: Whether to write the IDF without running EnergyPlus.
            是否只生成 IDF 文件, 不运行 EnergyPlus.

    Returns:
        OSM and IDF files.
        OSM 和 IDF 文件.
    """
    openstudio_exe = energy_folders.openstudio_exe
    if openstudio_exe is None:
        raise FileNotFoundError(
            "OpenStudio was not found. Select its folder with configure_runtime(...)."
        )
    measure_libraries = cast(
        Optional[str],
        energy_folders.honeybee_openstudio_gem_path,
    )

    osw_path = osw_path.absolute()
    run_folder = osw_path.parent / "run"
    osm_file = run_folder / "in.osm"
    idf_file = run_folder / "in.idf"
    original_idf_file = run_folder / "pre-preprocess.idf"

    failure = run_engine(
        "OpenStudio",
        [
            openstudio_exe,
            *(
                ["-I", measure_libraries]
                if measure_libraries is not None
                else []
            ),
            "run",
            "--show-stdout",
            "-w",
            str(osw_path),
            *(["-m"] if measures_only else []),
        ],
        osw_path.parent,
        None if measures_only else "day",
        lambda _bar, line: (message_level(OPENSTUDIO_RULES, line), line),
        # The simulated days are unknown until OpenStudio has written the IDF file.
        # OpenStudio 写完 IDF 文件之前, 不知道要模拟多少天.
        total=1 if measures_only else 365,
        follow=None if measures_only else _result_progress(run_folder),
        silent=silent,
        leave=leave,
    )
    if failure is not None:
        _check_sim_err(run_folder / "eplusout.err", silent)
        raise RuntimeError(f"OpenStudio failed in '{osw_path.parent}':\n{failure}")
    delete_paths(run_folder / name for name in _OPENSTUDIO_FILES)
    for name in ("generated_files", "reports"):
        # Only measures write into them. Otherwise, they are empty.
        # 只有 measure 会写入这些文件夹, 否则它们是空的.
        with suppress(OSError):
            (osw_path.parent / name).rmdir()

    osm = str(osm_file) if osm_file.is_file() else None
    if not original_idf_file.is_file():
        return osm, None

    # OpenStudio changes in.idf for its own run, so take the original.
    # OpenStudio 为自己的运行修改了 in.idf, 所以使用原文件.
    original_idf_file.replace(idf_file)
    return osm, str(idf_file)


@contextmanager
def _upstream_messages() -> Generator[None]:
    """Log what Ladybug Tools and the OpenStudio SDK print.

    Printed text would break the progress bars.

    把 Ladybug Tools 和 OpenStudio SDK 输出的文字写入日志. 直接输出的文字会打乱进度条.

    Args:
        None.

    Returns:
        Iterator context in which a model is translated.
        上下文管理器, 在其中转换模型.
    """
    with _UPSTREAM_LOCK:
        console = openstudio.Logger.instance().standardOutLogger()
        messages = openstudio.StringStreamLogSink()
        messages.setLogLevel(openstudio.Warn)
        console.disable()
        printed = StringIO()
        try:
            with redirect_stdout(printed):
                yield
        finally:
            console.enable()
            messages.disable()
            for line in printed.getvalue().splitlines():
                logger.log(
                    message_level(LADYBUG_RULES, line),
                    f"Ladybug Tools: {line}",
                )
            for message in messages.logMessages():
                # The OpenStudio program writes the level in this way.
                # OpenStudio 程序用这种格式输出级别.
                level_name = ("Warn", "Error", "Fatal")[message.logLevel()]
                line = f"<{level_name}> {message.logMessage()}"
                logger.log(
                    message_level(OPENSTUDIO_RULES, line),
                    f"OpenStudio: {line}",
                )


def _check_sim_err(
    err_file: Optional[Union[str, "PathLike[str]"]],
    silent: bool,
) -> Optional[str]:
    """Log the problems in an EnergyPlus ERR file and raise on fatal errors.

    把 EnergyPlus ERR 文件里的问题写入日志, 遇到致命错误时抛出异常.

    Args:
        err_file: Optional EnergyPlus ERR file path.
            可选的 EnergyPlus ERR 文件路径.
        silent: Whether to hide the warnings. Severe errors are always shown.
            是否隐藏警告, 严重错误始终显示.

    Returns:
        ERR file contents when an ERR file exists, otherwise ``None``.
        ERR 文件的内容, 没有 ERR 文件时为 ``None``.
    """
    if err_file is None:
        return None

    err_path = Path(err_file)
    if not err_path.is_file():
        return None

    err = Err(str(err_path))
    severe_errors = cast(
        List[str],
        err.severe_errors
    )
    for severe_err in severe_errors:
        logger.warning(severe_err)

    # EnergyPlus reports a version mismatch only as a warning, even when it is
    # the reason why the run fails.
    # 版本不一致时 EnergyPlus 只给出警告, 即使它就是运行失败的原因.
    version_notes = [
        f"{warning.strip()}. Select the matching engines with "
        + "configure_runtime(...), or run the OSM file with "
        + "run_osm_simulation(...), which lets the configured OpenStudio "
        + "write the IDF."
        for warning in cast(List[str], err.warnings)
        if "Version: in IDF=" in warning
    ]

    fatal_errors = cast(
        List[str],
        err.fatal_errors
    )
    if len(fatal_errors) > 0:
        logger.warning(err.file_contents)
        raise RuntimeError(
            "\n".join([*fatal_errors, *version_notes])
        )

    for version_note in version_notes:
        logger.warning(version_note)

    if not silent:
        # A long warning goes on in the next lines, which are marked with "~~~".
        # 较长的警告会在后面的行里继续, 这些行带有 "~~~" 标记.
        text = re.sub(r"\n[ *]*~~~[ *]*", " ", cast(str, err.file_contents))
        for line in text.splitlines():
            if "** Warning **" in line:
                logger.log(
                    message_level(ENERGYPLUS_RULES, line),
                    f"EnergyPlus: {line.split('** Warning **')[1].strip()}",
                )

    return err.file_contents


@_upstream_messages()
def write_hbjson_2_osm(
    hbjson_file: Union[str, "PathLike[str]"],
    epw_file: Union[str, "PathLike[str]"],
    folder: Optional[Union[str, "PathLike[str]"]] = None,
    sim_par: Optional[SimulationParameter] = None,
    measures: Optional[List["Measure"]] = None,
    add_str: Optional[Sequence[Optional[str]]] = None,
    *,
    write_sim_param_json: bool = False,
) -> "SimulationFiles":
    """Write a Honeybee model and simulation inputs to an OpenStudio folder.

    把 Honeybee 模型和模拟设置写入 OpenStudio 文件夹.

    Args:
        hbjson_file: Honeybee model file.
            Honeybee 模型文件 (HBJSON).
        epw_file: EPW weather file.
            EPW 天气文件.
        folder: Optional output folder, a different one for each model. The files of
            a previous run are deleted first. Defaults to
            ``<simulation folder>/<HBJSON name>/openstudio``.
            可选的输出文件夹, 每个模型要用不同的文件夹. 开始前会删除上次运行的文件.
            默认为 ``<simulation folder>/<HBJSON name>/openstudio``.
        sim_par: Optional Honeybee Energy simulation parameter object.
            可选的 Honeybee Energy 模拟参数.
        measures: Optional OpenStudio measures.
            可选的 OpenStudio measure.
        add_str: Optional IDF strings injected during translation.
            可选, 转换时加入的 IDF 文本.
        write_sim_param_json: Whether to write ``simulation_parameters.json``.
            是否写入 ``simulation_parameters.json``.

    Returns:
        Generated OSM, OSW, IDF, and optional simulation parameter file paths.
        生成的 OSM, OSW, IDF 文件路径, 以及可选的模拟参数文件路径.
    """
    hbjson_path = Path(hbjson_file)
    if not hbjson_path.is_file() or hbjson_path.suffix.lower() != ".hbjson":
        raise FileNotFoundError(
            f"HBJSON file '{hbjson_file}' does not exist or is not a valid HBJSON file."
        )
    hb_model = cast(Model, Model.from_hbjson(
        str(hbjson_path),
        cleanup_irrational=True,
    ))

    epw_path = Path(epw_file).absolute()
    if not epw_path.is_file() or epw_path.suffix.lower() != ".epw":
        raise FileNotFoundError(
            f"EPW file '{epw_file}' does not exist or is not a valid EPW file."
        )


    if sim_par is None:
        sim_par = SimulationParameter()
        sim_par.output.add_zone_energy_use()
        sim_par.output.add_hvac_energy_use()
        sim_par.output.add_electricity_generation()
    else:
        sim_par = sim_par.duplicate()


    # Without design days in sim_par, use the .ddy file next to the EPW file, or
    # estimate them from the EPW file.
    # sim_par 没有设计日时, 使用 EPW 文件旁边的 .ddy 文件, 没有时由 EPW 文件估算.
    if len(sim_par.sizing_parameter.design_days) == 0:
        ddy_path = epw_path.with_suffix(".ddy")
        ddy_error: Optional[Exception] = None

        if ddy_path.is_file():
            try:
                sim_par.sizing_parameter.add_from_ddy_996_004(
                    str(ddy_path)
                )
            except (AssertionError, ValueError) as error:
                ddy_error = error

        if len(sim_par.sizing_parameter.design_days) == 0:
            if ddy_path.is_file() and ddy_error is not None:
                warning_msg = (
                    "No ddy_file was input into the sim_par sizing parameters "
                    "and the .ddy file next to the epw_file could not be parsed "
                    f"({ddy_error})."
                )
            elif ddy_path.is_file():
                warning_msg = (
                    "No ddy_file was input into the sim_par sizing parameters "
                    "and no design days were found in the .ddy file next to "
                    "the epw_file."
                )
            else:
                warning_msg = (
                    "No ddy_file was input into the sim_par sizing parameters "
                    "and no .ddy file was found next to the epw_file."
                )

            epw = EPW(
                str(epw_path)
            )
            sim_par.sizing_parameter.design_days = [
                epw.approximate_design_day("WinterDesignDay"),
                epw.approximate_design_day("SummerDesignDay"),
            ]
            logger.warning(
                warning_msg
                + " Design days were generated from the input epw_file, "
                +"but this is less accurate than design days from DDY files.",
                stacklevel=2
            )

    # The efficiency standards need the climate zone, which the .stat file contains.
    # 节能标准需要气候区, .stat 文件里有这项数据.
    if sim_par.sizing_parameter.climate_zone is None:
        stat_path = epw_path.with_suffix(".stat")
        if stat_path.is_file():
            stat = STAT(str(stat_path))
            sim_par.sizing_parameter.climate_zone = stat.ashrae_climate_zone

    output_dir = Path(folder).absolute() if folder is not None \
        else Path(
            cast(str, hb_folders.default_simulation_folder)
        ) / hbjson_path.stem / "openstudio"
    # Nothing else is deleted, because the folder can contain other results.
    # 不删除其他内容, 因为文件夹里可能有别的结果.
    for name in ("run", "schedules"):
        if (output_dir / name).is_dir():
            shutil.rmtree(output_dir / name)
    output_dir.mkdir(parents=True, exist_ok=True)

    if write_sim_param_json:
        sim_par_json = output_dir / "simulation_parameters.json"
        sim_par_json.write_text(
            json.dumps(
                sim_par.to_dict(),
                ensure_ascii=False,
                indent=4,
            ),
            encoding="utf-8"
        )
    else:
        sim_par_json = None

    osm_file, osw_file, idf_file = cast(
        Tuple[str, str, str],
        to_openstudio_sim_folder(
            model = hb_model,
            directory = str(output_dir),
            epw_file = str(epw_path),
            sim_par = sim_par,
            # It is only created if the model has schedules that need a file.
            # 只有模型的时间表需要文件时才会创建.
            schedule_directory = str(output_dir / "schedules"),
            enforce_rooms = True,
            additional_measures = measures,
            strings_to_inject = _added_text(add_str),
        )
    )

    osm_path = Path(osm_file)
    if not osm_path.is_file():
        raise RuntimeError(
            f"OpenStudio OSM file was not generated: {osm_path}"
        )

    osw_path = Path(osw_file) if osw_file is not None else None
    idf_path = Path(idf_file) if idf_file is not None else None

    return {
        "osm": osm_path,
        "osw": osw_path,
        "idf": idf_path,
        "sim_params": sim_par_json
    }

def run_energy_simulation(
    ops_files: "SimulationFiles",
    epw_file: Union[str, "PathLike[str]"],
    silent: bool = False,
    leave: Optional[bool] = None,
) -> "EnergySimulationResult":
    """Run EnergyPlus from generated OpenStudio simulation files.

    用生成的 OpenStudio 文件运行 EnergyPlus.

    Args:
        ops_files: Files generated by ``write_hbjson_2_osm``.
            ``write_hbjson_2_osm`` 生成的文件.
        epw_file: EPW weather file.
            EPW 天气文件.
        silent: Whether to hide the log messages. The progress bar stays.
            是否隐藏日志, 进度条仍然显示.
        leave: Whether the finished progress bar stays. ``None`` removes it only if
            it is inside another progress bar.
            完成后是否保留进度条. ``None`` 表示只有嵌套在另一个进度条里时才移除.

    Returns:
        Generated OSM, IDF, SQL, ZSZ, RDD, HTML, and ERR result paths.
        OSM, IDF, SQL, ZSZ, RDD, HTML 和 ERR 文件的路径.
    """
    epw_path = Path(epw_file)
    if not epw_path.is_file() or epw_path.suffix.lower() != ".epw":
        raise FileNotFoundError(
            f"EPW file '{epw_file}' does not exist or is not a valid EPW file."
        )

    osm_path = ops_files.get("osm")
    osw_path = ops_files.get("osw")
    idf_path = ops_files.get("idf")

    if not osm_path.is_file():
        raise FileNotFoundError(
            f"OpenStudio OSM file '{osm_path}' does not exist."
        )

    # There is only an OSW file if OpenStudio still has to apply a measure or an
    # efficiency standard.
    # 只有 OpenStudio 还需要执行 measure 或节能标准时, 才有 OSW 文件.
    if osw_path is not None and osw_path.is_file():
        osm_file, idf_file = _run_osw(
            osw_path,
            silent,
            leave,
            measures_only=False,
        )

        if idf_file is None:
            raise RuntimeError(
                f"OpenStudio simulation did not generate an IDF file: {osw_path}"
            )

        osm_path = Path(osm_file) if osm_file is not None else osm_path
        idf_path = Path(idf_file)

        sql, zsz, rdd, html, err = _result_files(idf_path.parent)

    else:
        if idf_path is None or not idf_path.is_file():
            raise FileNotFoundError(
                f"OpenStudio IDF file '{idf_path}' does not exist."
                " Run write_hbjson_2_osm(...) first."
            )
        sql, zsz, rdd, html, err = _run_idf(
            idf_path,
            epw_path,
            silent,
            leave,
        )

    err = Path(err) if err is not None else None
    _check_sim_err(err, silent)

    if sql is None:
        raise RuntimeError(
            f"EnergyPlus simulation did not generate an SQL file: {idf_path}"
        )

    sql = Path(sql)
    zsz = Path(zsz) if zsz is not None else None
    rdd = Path(rdd) if rdd is not None else None
    html = Path(html) if html is not None else None

    return {
        "osm": osm_path,
        "idf": idf_path,
        "sql": sql,
        "zsz": zsz,
        "rdd": rdd,
        "html": html,
        "err": err,
    }

def run_idf_simulation(
    idf_path: Union[str, "PathLike[str]"],
    epw_path: Union[str, "PathLike[str]"],
    add_str: Optional[Sequence[Optional[str]]] = None,
    silent: bool = False,
    leave: Optional[bool] = None,
    folder: Optional[Union[str, "PathLike[str]"]] = None,
) -> "RunIDFResult":
    """Run an EnergyPlus IDF file.

    EnergyPlus simulates a copy with the name ``in.idf``, so the IDF file itself
    stays as it is. Only a file that already is this ``in.idf`` receives the added
    strings itself, and the next run replaces them.

    用 EnergyPlus 模拟一个 IDF 文件. EnergyPlus 模拟的是名为 ``in.idf`` 的副本, 所以原
    IDF 文件不变. 只有原文件本身就是这个 ``in.idf`` 时, 添加的文本才会直接写入原文件,
    下次运行会替换它们.

    Args:
        idf_path: IDF file path.
            IDF 文件路径.
        epw_path: EPW weather file path.
            EPW 天气文件路径.
        add_str: Optional IDF strings added to the copy.
            可选, 加到副本里的 IDF 文本.
        silent: Whether to hide the log messages. The progress bar stays.
            是否隐藏日志, 进度条仍然显示.
        leave: Whether the finished progress bar stays. ``None`` removes it only if
            it is inside another progress bar.
            完成后是否保留进度条. ``None`` 表示只有嵌套在另一个进度条里时才移除.
        folder: Optional output folder. Defaults to the folder of the IDF file. Two
            IDF files in one folder would replace each other's results.
            可选的输出文件夹, 默认为 IDF 文件所在的文件夹. 同一文件夹里的两个 IDF
            文件会互相覆盖结果.

    Returns:
        Generated SQL, ZSZ, RDD, and HTML result paths.
        SQL, ZSZ, RDD 和 HTML 结果文件的路径.
    """
    source = Path(idf_path).absolute()
    output_folder = Path(folder).absolute() if folder is not None else source.parent
    output_folder.mkdir(parents=True, exist_ok=True)
    idf_copy = output_folder / "in.idf"
    _write_idf(source, idf_copy, add_str)

    sql, zsz, rdd, html, err = _run_idf(idf_copy, Path(epw_path), silent, leave)

    err = Path(err) if err is not None else None
    _check_sim_err(err, silent)
    if sql is None:
        raise RuntimeError(
            f"EnergyPlus simulation did not generate an SQL file: {idf_copy}"
        )

    sql = Path(sql)
    zsz = Path(zsz) if zsz is not None else None
    rdd = Path(rdd) if rdd is not None else None
    html = Path(html) if html is not None else None

    return {
        "sql": sql,
        "zsz": zsz,
        "rdd":  rdd,
        "html": html,
    }


def run_osw_simulation(
    osw_file: Union[str, "PathLike[str]"],
    epw_file: Union[str, "PathLike[str]"],
    add_str: Optional[Sequence[Optional[str]]] = None,
    silent: bool = False,
    leave: Optional[bool] = None,
) -> "RunOSWResult":
    """Run an OpenStudio workflow and the generated IDF.

    The results are written to the folder of the OSW file, because the paths in
    this file are relative to it.

    运行 OpenStudio 工作流, 再模拟生成的 IDF 文件. 结果写入 OSW 文件所在的文件夹,
    因为 OSW 文件里的路径以它为基准.

    Args:
        osw_file: OpenStudio workflow file.
            OpenStudio 工作流文件 (OSW).
        epw_file: EPW weather file.
            EPW 天气文件.
        add_str: Optional IDF strings appended before EnergyPlus simulation.
            可选, EnergyPlus 模拟前追加的 IDF 文本.
        silent: Whether to hide the log messages. The progress bar stays.
            是否隐藏日志, 进度条仍然显示.
        leave: Whether the finished progress bar stays. ``None`` removes it only if
            it is inside another progress bar.
            完成后是否保留进度条. ``None`` 表示只有嵌套在另一个进度条里时才移除.

    Returns:
        Generated OSM, IDF, SQL, ZSZ, RDD, and HTML result paths.
        OSM, IDF, SQL, ZSZ, RDD 和 HTML 文件的路径.
    """
    osw_path = Path(osw_file)
    if not osw_path.is_file() or osw_path.suffix.lower() != ".osw":
        raise FileNotFoundError(
            f"OpenStudio OSW file '{osw_file}' does not exist or is not a valid OSW file."
        )

    epw_path = Path(epw_file)
    if not epw_path.is_file() or epw_path.suffix.lower() != ".epw":
        raise FileNotFoundError(
            f"EPW file '{epw_file}' does not exist or is not a valid EPW file."
        )

    osm, idf = _run_osw(osw_path, silent, leave)

    osm_path = Path(osm) if osm is not None else None
    idf_path = Path(idf) if idf is not None else None

    if osm_path is None or not osm_path.is_file():
        raise RuntimeError(
            f"OpenStudio workflow did not generate an OSM file: {osw_path}"
        )

    if idf_path is None or not idf_path.is_file():
        raise RuntimeError(
            f"OpenStudio workflow did not generate an IDF file: {osw_path}"
        )

    _write_idf(idf_path, idf_path, add_str)

    sql, zsz, rdd, html, err = _run_idf(idf_path, epw_path, silent, leave)

    _check_sim_err(err, silent)

    if sql is None:
        raise RuntimeError(
            f"EnergyPlus simulation did not generate an SQL file: {idf_path}"
        )

    return {
        "osm": osm_path,
        "idf": idf_path,
        "sql": Path(sql),
        "zsz": Path(zsz) if zsz is not None else None,
        "rdd": Path(rdd) if rdd is not None else None,
        "html": Path(html) if html is not None else None,
    }


def run_osm_simulation(
    osm_file: Union[str, "PathLike[str]"],
    epw_file: Union[str, "PathLike[str]"],
    add_str: Optional[Sequence[Optional[str]]] = None,
    silent: bool = False,
    leave: Optional[bool] = None,
    folder: Optional[Union[str, "PathLike[str]"]] = None,
) -> "RunOSMResult":
    """Run an OpenStudio model through an OSW file and EnergyPlus.

    通过 OSW 文件和 EnergyPlus 模拟一个 OpenStudio 模型.

    Args:
        osm_file: OpenStudio model file.
            OpenStudio 模型文件 (OSM).
        epw_file: EPW weather file.
            EPW 天气文件.
        add_str: Optional IDF strings appended before EnergyPlus simulation.
            可选, EnergyPlus 模拟前追加的 IDF 文本.
        silent: Whether to hide the log messages. The progress bar stays.
            是否隐藏日志, 进度条仍然显示.
        leave: Whether the finished progress bar stays. ``None`` removes it only if
            it is inside another progress bar.
            完成后是否保留进度条. ``None`` 表示只有嵌套在另一个进度条里时才移除.
        folder: Optional output folder. Defaults to the folder of the OSM file. Two
            OSM files in one folder would replace each other's results.
            可选的输出文件夹, 默认为 OSM 文件所在的文件夹. 同一文件夹里的两个 OSM
            文件会互相覆盖结果.

    Returns:
        Generated IDF, SQL, ZSZ, RDD, and HTML result paths.
        IDF, SQL, ZSZ, RDD 和 HTML 文件的路径.
    """
    osm_path = Path(osm_file).absolute()
    if not osm_path.is_file() or osm_path.suffix.lower() != ".osm":
        raise FileNotFoundError(
            f"OSM file does not exist or is not an OSM file: {osm_path}"
        )

    epw_path = Path(epw_file).absolute()
    if not epw_path.is_file() or epw_path.suffix.lower() != ".epw":
        raise FileNotFoundError(
            f"EPW file does not exist or is not an EPW file: {epw_path}"
        )

    osm_dir = osm_path.parent
    osw_dir = Path(folder).absolute() if folder is not None else osm_dir
    osw_dir.mkdir(parents=True, exist_ok=True)
    osw_path = osw_dir / "workflow.osw"

    osw_data: Dict[str, Union[str, List[str]]] = {
        "seed_file": str(osm_path),
        "weather_file": str(epw_path),
    }

    # CSV files of the schedules, one folder above the OSM file or next to it.
    # 时间表的 CSV 文件, 在 OSM 文件的上一级文件夹或旁边.
    schedule_dir_1 = osm_dir.parent / "schedules"
    schedule_dir_2 = osm_dir / "schedules"

    if schedule_dir_1.is_dir():
        osw_data["file_paths"] = [str(schedule_dir_1)]
    elif schedule_dir_2.is_dir():
        osw_data["file_paths"] = [str(schedule_dir_2)]

    osw_path.write_text(
        json.dumps(
            osw_data,
            indent=4,
        ),
        encoding="utf-8",
    )

    _, idf_file = _run_osw(osw_path, silent, leave)

    if idf_file is None:
        raise RuntimeError(
            f"OpenStudio CLI did not generate an IDF file: {osw_path}"
        )

    idf_path = Path(idf_file)
    if not idf_path.is_file():
        raise RuntimeError(
            f"IDF file was not generated: {idf_path}"
        )

    _write_idf(idf_path, idf_path, add_str)

    sql, zsz, rdd, html, err = _run_idf(idf_path, epw_path, silent, leave)

    _check_sim_err(err, silent)

    if sql is None:
        raise RuntimeError(
            f"EnergyPlus simulation did not generate an SQL file: {idf_path}"
        )

    return {
        "idf": idf_path,
        "sql": Path(sql),
        "zsz": Path(zsz) if zsz is not None else None,
        "rdd": Path(rdd) if rdd is not None else None,
        "html": Path(html) if html is not None else None,
    }
