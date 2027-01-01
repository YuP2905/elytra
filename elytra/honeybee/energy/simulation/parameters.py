"""Parameters of the energy simulation.

能耗模拟的参数.
"""

from __future__ import annotations
from typing import (
    Union,
    Sequence,
    Literal,
    Optional,
    cast,
    TYPE_CHECKING,
)
if TYPE_CHECKING:
    from os import PathLike
    from ladybug.analysisperiod import AnalysisPeriod
    from honeybee_energy.measure import MeasureArgument
    from ..typing import (
        LoadType,
        ReportFrequency,
        SolarDistributionKeys,
        EfficiencyStandardKeys,
        CalculationMethod,
        UpdateMethod,
        TerrainValues,
        MeasureArgumentValues,
    )

from honeybee_energy.measure import Measure
from honeybee_energy.simulation.control import SimulationControl
from honeybee_energy.simulation.daylightsaving import DaylightSavingTime
from honeybee_energy.simulation.output import SimulationOutput
from honeybee_energy.simulation.parameter import SimulationParameter
from honeybee_energy.simulation.runperiod import RunPeriod
from honeybee_energy.simulation.shadowcalculation import ShadowCalculation
from honeybee_energy.simulation.sizing import SizingParameter
from ladybug.dt import (
    Date,
    DateTime,
)
from pathlib import Path

from ....logger import logger
from ..config import (
    EFF_STANDARDS,
    SOLAR_DISTRIBUTIONS,
)


def load_measure(
    measure_path: Union[str, "PathLike[str]"],
    arguments: Optional["MeasureArgumentValues"] = None,
) -> Measure:
    """Load an OpenStudio measure folder and set measure arguments.

    读取 OpenStudio measure 文件夹并设置参数.

    Args:
        measure_path: OpenStudio measure folder containing ``measure.rb`` and
            ``measure.xml``.
            包含 ``measure.rb`` 和 ``measure.xml`` 的 measure 文件夹.
        arguments: Measure argument values keyed by argument identifier.
            measure 的参数值, 以参数标识为键.

    Returns:
        A validated Honeybee Energy measure object.
        通过检查的 Honeybee Energy measure 对象.
    """
    measure_dir = Path(measure_path)
    if not measure_dir.is_dir():
        raise NotADirectoryError(
            f"Measure folder does not exist: {measure_dir}"
        )

    measure_rb = measure_dir / "measure.rb"
    measure_xml = measure_dir / "measure.xml"

    if not measure_rb.is_file():
        raise FileNotFoundError(
            f"OpenStudio measure.rb was not found: {measure_rb}"
        )

    if not measure_xml.is_file():
        raise FileNotFoundError(
            f"OpenStudio measure.xml was not found: {measure_xml}"
        )

    measure = Measure(str(measure_dir))

    if arguments is not None:
        for arg in measure.arguments:
            arg = cast("MeasureArgument", arg)
            if arg.identifier not in arguments:
                continue

            value = arguments[arg.identifier]

            if value is None:
                continue

            # An argument without choices has (None,), and Grasshopper fills in "None".
            # 没有可选项的参数是 (None,), Grasshopper 会填入 "None".
            if (
                arg.valid_choices == (None,)
                and str(value) == "None"
            ):
                continue

            # Upstream converts the value with bool(), and bool("False") is True.
            # 官方代码用 bool() 转换数值, 而 bool("False") 是 True.
            arg.value = False if value is False else str(value)

    measure.validate()

    return measure

def simulation_output(
    zone_energy_use: bool = False,
    system_energy_use: bool = False,
    gains_and_losses: bool = False,
    comfort_metrics: bool = False,
    surface_temperature: bool = False,
    surface_energy_flow: bool = False,
    load_type: "LoadType" = "All",
    report_frequency: "ReportFrequency" = "Hourly",
) -> SimulationOutput:
    """Create an EnergyPlus output request for common simulation results.

    请求常用的 EnergyPlus 输出.

    Args:
        zone_energy_use: Request zone-level energy use outputs.
            请求各热区的能耗.
        system_energy_use: Request HVAC and electricity generation outputs.
            请求 HVAC 能耗和发电量.
        gains_and_losses: Request thermal gain and loss outputs.
            请求得热和失热.
        comfort_metrics: Request comfort and unmet-hours outputs.
            请求舒适度和未达到 setpoint 的小时数.
        surface_temperature: Request surface temperature outputs.
            请求表面温度.
        surface_energy_flow: Request surface energy flow outputs.
            请求表面热流.
        load_type: Energy load type used by zone and gains/losses requests.
            热区能耗和得失热的负荷类型.
        report_frequency: EnergyPlus reporting frequency.
            EnergyPlus 输出结果的时间间隔.

    Returns:
        A Honeybee Energy simulation output object.
        Honeybee Energy 的模拟输出对象.
    """

    sim_output = SimulationOutput(
        reporting_frequency=report_frequency
    )

    if zone_energy_use:
        sim_output.add_zone_energy_use(load_type)

    if system_energy_use:
        sim_output.add_hvac_energy_use()
        sim_output.add_electricity_generation()

    if gains_and_losses:
        # Gains and losses do not have the type "All".
        # 得热和失热没有 "All" 类型.
        gains_load_type = "Total" if load_type == "All" else load_type
        sim_output.add_gains_and_losses(gains_load_type)

    if comfort_metrics:
        sim_output.add_comfort_metrics()
        sim_output.add_unmet_hours()

    if surface_temperature:
        sim_output.add_surface_temperature()

    if surface_energy_flow:
        sim_output.add_surface_energy_flow()

    return sim_output


def custom_simulation_output(
    output_names: Sequence[str],
    base_sim_output: Optional[SimulationOutput] = None,
    report_frequency: Optional["ReportFrequency"] = None,
    summary_reports: Optional[Sequence[str]] = None,
    unmet_setpt_tol: Optional[float] = None,
) -> SimulationOutput:
    """Create an EnergyPlus output request from explicit output names.

    按名称请求 EnergyPlus 输出.

    Args:
        output_names: EnergyPlus output variable names.
            EnergyPlus 输出变量名称.
        base_sim_output: Existing output request to duplicate before editing.
            已有的输出请求, 先复制再修改.
        report_frequency: EnergyPlus reporting frequency.
            EnergyPlus 输出结果的时间间隔.
        summary_reports: EnergyPlus summary report names.
            EnergyPlus 汇总报告名称.
        unmet_setpt_tol: Difference from the setpoint in C that counts as unmet.
            和 setpoint 相差多少 C 算作未达到.

    Returns:
        A Honeybee Energy simulation output object.
        Honeybee Energy 的模拟输出对象.
    """
    sim_output = (
        base_sim_output.duplicate()
        if base_sim_output is not None
        else SimulationOutput()
    )

    if report_frequency is not None:
        sim_output.reporting_frequency = report_frequency.title()

    if output_names is not None:
        for o_n in output_names:
            sim_output.add_output(o_n)

    if summary_reports is not None:
        for report in summary_reports:
            sim_output.add_summary_report(report)

    if unmet_setpt_tol is not None:
        sim_output.unmet_setpoint_tolerance = unmet_setpt_tol

    return sim_output


def simulation_control(
    do_zone_sizing: bool = True,
    do_system_sizing: bool = True,
    do_plant_sizing: bool = True,
    for_sizing_period: bool = False,
    for_run_period: bool = True,
) -> SimulationControl:
    """Create simulation control flags for sizing and run periods.

    设置 EnergyPlus 要计算的设备容量和模拟时段.

    Args:
        do_zone_sizing: Run zone sizing calculations.
            计算热区的设备容量.
        do_system_sizing: Run system sizing calculations.
            计算空气系统的设备容量.
        do_plant_sizing: Run plant sizing calculations.
            计算水系统的设备容量.
        for_sizing_period: Run the sizing periods.
            模拟设计日等 sizing 时段.
        for_run_period: Run the weather file run period.
            模拟天气文件的 RunPeriod.

    Returns:
        A Honeybee Energy simulation control object.
        Honeybee Energy 的模拟控制对象.
    """
    return SimulationControl(
        do_zone_sizing,
        do_system_sizing,
        do_plant_sizing,
        for_sizing_period,
        for_run_period,
    )


def shadow_calculation(
    solar_dist: Optional["SolarDistributionKeys"] = None,
    calc_method: Optional["CalculationMethod"] = None,
    update_method: Optional["UpdateMethod"] = None,
    frequency: Optional[int] = None,
    max_figures: Optional[int] = None,
) -> ShadowCalculation:
    """Create EnergyPlus shadow calculation settings.

    设置 EnergyPlus 的阴影计算.

    Args:
        solar_dist: Solar distribution key or EnergyPlus value. Defaults to
            ``FullExteriorWithReflections``.
            太阳辐射的分布方式, 编号或 EnergyPlus 名称,
            默认为 ``FullExteriorWithReflections``.
        calc_method: Shadow calculation method. Defaults to ``PolygonClipping``.
            阴影计算方法, 默认为 ``PolygonClipping``.
        update_method: Shadow calculation update method. Defaults to ``Periodic``.
            阴影更新方式, 默认为 ``Periodic``.
        frequency: Days between two shadow calculations, only for ``Periodic``. Defaults
            to 30.
            每隔多少天重新计算阴影, 只用于 ``Periodic``, 默认为 30.
        max_figures: Maximum number of figures in shadow overlaps. Defaults to 15000.
            阴影重叠图形的最大数量, 默认为 15000.

    Returns:
        A Honeybee Energy shadow calculation object.
        Honeybee Energy 的阴影计算对象.
    """

    solar_dist = "FullExteriorWithReflections" if solar_dist is None else solar_dist
    try:
        solar_dist = SOLAR_DISTRIBUTIONS[solar_dist]
    except KeyError as e:
        raise ValueError(
            f"Invalid solar distribution key: {solar_dist}. "
            f"Valid keys are: {", ".join(SOLAR_DISTRIBUTIONS.keys())}"
        ) from e

    calc_method = "PolygonClipping" if calc_method is None else calc_method
    update_method = "Periodic" if update_method is None else update_method
    frequency = 30 if frequency is None else frequency
    max_figures = 15000 if max_figures is None else max_figures

    return ShadowCalculation(
        solar_dist,
        calc_method,
        update_method,
        frequency,
        max_figures,
    )


def sizing_parameter(
    ddy_file: Optional[Union[str, "PathLike[str]"]] = None,
    filter_ddays: Optional[Literal[False, 0, 1, 2]] = None,
    heating_fac: Optional[float] = None,
    cooling_fac: Optional[float] = None,
    eff_standard: Optional["EfficiencyStandardKeys"] = None,
    climate_zone: Optional[str] = None,
    bldg_type: Optional[str] = None,
) -> SizingParameter:
    """Create sizing parameters for EnergyPlus translation.

    设置 EnergyPlus 的设备容量计算 (sizing).

    Args:
        ddy_file: Optional DDY file used to load design days.
            可选, 用于读取设计日的 DDY 文件.
        filter_ddays: Design days of the DDY file to use. 1: 99.6% and 0.4%, 2: 99% and
            1%, otherwise all.
            使用 DDY 文件里的哪些设计日. 1: 99.6% 和 0.4%, 2: 99% 和 1%, 其他值: 全部.
        heating_fac: Heating sizing factor. Defaults to 1.25.
            采暖容量的放大系数, 默认为 1.25.
        cooling_fac: Cooling sizing factor. Defaults to 1.15.
            制冷容量的放大系数, 默认为 1.15.
        eff_standard: ASHRAE or DOE efficiency standard key, such as ``2019``.
            ASHRAE 或 DOE 节能标准, 例如 ``2019``.
        climate_zone: ASHRAE climate zone, such as ``3C``.
            ASHRAE 气候区, 例如 ``3C``.
        bldg_type: Building type used with efficiency standards.
            节能标准使用的建筑类型.

    Returns:
        A Honeybee Energy sizing parameter object.
        Honeybee Energy 的设备容量计算参数对象.
    """
    if eff_standard is not None and (
        heating_fac is not None or cooling_fac is not None
    ):
        logger.warning(
            "Applying an ASHRAE efficiency standard requires the use of "
            "a heating factor of 1.25 and a cooling factor of 1.15. "
            "The input heating_fac and cooling_fac may be ignored during "
            "OpenStudio translation.",
        )

    heating_fac = 1.25 if heating_fac is None else heating_fac
    cooling_fac = 1.15 if cooling_fac is None else cooling_fac

    sizing = SizingParameter(
        None,
        heating_fac,
        cooling_fac,
    )

    if ddy_file is not None:
        # Upstream needs text.
        # 官方代码需要字符串.
        ddy_path = str(ddy_file)
        if filter_ddays == 1:
            sizing.add_from_ddy_996_004(ddy_path)
        elif filter_ddays == 2:
            sizing.add_from_ddy_990_010(ddy_path)
        else:
            sizing.add_from_ddy(ddy_path)

    if eff_standard is not None:
        sizing.efficiency_standard = EFF_STANDARDS[eff_standard]
    if climate_zone is not None:
        sizing.climate_zone = climate_zone
    if bldg_type is not None:
        sizing.building_type = bldg_type

    return sizing


def simulation_parameter(
    north: Optional[float] = None,
    output: Optional[SimulationOutput] = None,
    run_period: Optional["AnalysisPeriod"]= None,
    daylight_saving: Optional["AnalysisPeriod"] = None,
    holidays: Optional[Sequence[str]] = None,
    start_dow: Optional[str] = None,
    timestep: Optional[int] = None,
    terrain: Optional["TerrainValues"] = None,
    simulation_control: Optional["SimulationControl"] = None,
    shadow_calculation: Optional["ShadowCalculation"] = None,
    sizing_parameter: Optional["SizingParameter"] = None,
) -> SimulationParameter:
    """Create the full Honeybee Energy simulation parameter object.

    创建完整的 Honeybee Energy 模拟参数.

    Args:
        north: North angle in degrees, counterclockwise from the Y-axis.
            北向角, 单位为度, 从 Y 轴逆时针计算.
        output: Simulation output request. Defaults to zone and HVAC energy use.
            请求的模拟输出, 默认为热区能耗和 HVAC 能耗.
        run_period: Analysis period for the simulation. Defaults to the whole year.
            模拟时段, 默认为全年.
        daylight_saving: Daylight saving analysis period.
            夏令时时段.
        holidays: Holiday dates, such as ``25 Dec``.
            节假日日期, 例如 ``25 Dec``.
        start_dow: Day of the week on which the simulation starts, such as ``Sunday``.
            模拟第一天是星期几, 例如 ``Sunday``.
        timestep: Number of timesteps per hour. Defaults to 6.
            每小时的时间步数, 默认为 6.
        terrain: EnergyPlus terrain type. Defaults to ``City``.
            EnergyPlus 的地形类型, 默认为 ``City``.
        simulation_control: Simulation control settings.
            模拟控制设置.
        shadow_calculation: Shadow calculation settings.
            阴影计算设置.
        sizing_parameter: Sizing parameter settings.
            设备容量计算设置.

    Returns:
        A Honeybee Energy simulation parameter object.
        Honeybee Energy 的模拟参数对象.
    """
    north_value = 0.0 if north is None else north

    if output is None:
        output = SimulationOutput()
        output.add_zone_energy_use()
        output.add_hvac_energy_use()

    if run_period is None:
        run_period_obj = RunPeriod()
    else:
        run_period_obj = RunPeriod.from_analysis_period(run_period)


    if daylight_saving is not None:
        run_period_obj.daylight_saving_time = (
            DaylightSavingTime.from_analysis_period(
                daylight_saving
            )
        )

    if holidays is not None and len(holidays) != 0:
        try:
            dates = tuple(
                Date.from_date_string(date)
                for date in holidays
            )
        except ValueError:
            # Dates with a time, such as "25 Dec 12:00".
            # 带时间的日期, 例如 "25 Dec 12:00".
            dates = tuple(
                DateTime.from_date_time_string(date).date
                for date in holidays
            )
        run_period_obj.holidays = dates

    if start_dow is not None:
        run_period_obj.start_day_of_week = start_dow.title()

    timestep_value = 6 if timestep is None else timestep
    terrain_value = "City" if terrain is None else terrain.title()

    sim_par = SimulationParameter(
        output=output,
        run_period=run_period_obj,
        timestep=timestep_value,
        simulation_control=simulation_control,
        shadow_calculation=shadow_calculation,
        sizing_parameter=sizing_parameter,
        north_angle=north_value,  # pyright: ignore[reportArgumentType]
        terrain_type=terrain_value,
    )

    sim_par.north_angle = north_value

    return sim_par
