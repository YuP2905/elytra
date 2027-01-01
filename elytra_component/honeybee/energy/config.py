from __future__ import annotations
from typing import (
    Tuple,
    Dict,
    Iterable,
    TYPE_CHECKING,
)
if TYPE_CHECKING:
    from .typing import (
        EfficiencyStandardKeys,
        EfficiencyStandards,
        SolarDistributionKeys,
        SolarDistributionValues,
    )

from .typing import (
    EnergyResultName,
    FaceResultName,
    ComfortResultName,
)


from honeybee_energy.result.loadbalance import LoadBalance


SOLAR_DISTRIBUTIONS: Dict["SolarDistributionKeys", "SolarDistributionValues"] = {
    "0": "MinimalShadowing",
    "1": "FullExterior",
    "2": "FullInteriorAndExterior",
    "3": "FullExteriorWithReflections",
    "4": "FullInteriorAndExteriorWithReflections",
    "MinimalShadowing": "MinimalShadowing",
    "FullExterior": "FullExterior",
    "FullInteriorAndExterior": "FullInteriorAndExterior",
    "FullExteriorWithReflections": "FullExteriorWithReflections",
    "FullInteriorAndExteriorWithReflections": "FullInteriorAndExteriorWithReflections",
}

EFF_STANDARDS: Dict["EfficiencyStandardKeys", "EfficiencyStandards"] = {
    "DOE_Ref_Pre_1980": "DOE_Ref_Pre_1980",
    "DOE_Ref_1980_2004": "DOE_Ref_1980_2004",
    "ASHRAE_2004": "ASHRAE_2004",
    "ASHRAE_2007": "ASHRAE_2007",
    "ASHRAE_2010": "ASHRAE_2010",
    "ASHRAE_2013": "ASHRAE_2013",
    "ASHRAE_2016": "ASHRAE_2016",
    "ASHRAE_2019": "ASHRAE_2019",
    "pre_1980": "DOE_Ref_Pre_1980",
    "1980_2004": "DOE_Ref_1980_2004",
    "2004": "ASHRAE_2004",
    "2007": "ASHRAE_2007",
    "2010": "ASHRAE_2010",
    "2013": "ASHRAE_2013",
    "2016": "ASHRAE_2016",
    "2019": "ASHRAE_2019",
}

def _merge_outputs(
    base_outputs: Iterable[str],
    extra_outputs: Iterable[str],
) -> Tuple[str, ...]:
    """Merge default EnergyPlus output names with extra output names."""
    return tuple((*base_outputs, *extra_outputs))

def _as_outputs(
    names: Iterable[str],
) -> Tuple[str, ...]:
    """Store EnergyPlus output names with a fixed tuple structure."""
    return tuple(names)

# Outputs of real HVAC systems. Same names as in the official Grasshopper
# component "HB Read Room Energy Result".
COOLING_EXTRA_OUTPUTS: Tuple[str, ...] = (
    "Cooling Coil Electricity Energy",
    "Chiller Electricity Energy",
    "Zone VRF Air Terminal Cooling Electricity Energy",
    "VRF Heat Pump Cooling Electricity Energy",
    "Chiller Heater System Cooling Electricity Energy",
    "District Cooling Water Energy",
    "Evaporative Cooler Electricity Energy",
)
HEATING_EXTRA_OUTPUTS: Tuple[str, ...] = (
    "Boiler NaturalGas Energy",
    "Heating Coil Total Heating Energy",
    "Heating Coil NaturalGas Energy",
    "Heating Coil Electricity Energy",
    "Humidifier Electricity Energy",
    "Zone VRF Air Terminal Heating Electricity Energy",
    "VRF Heat Pump Heating Electricity Energy",
    "VRF Heat Pump Defrost Electricity Energy",
    "VRF Heat Pump Crankcase Heater Electricity Energy",
    "Chiller Heater System Heating Electricity Energy",
    "District Heating Water Energy",
    "Baseboard Electricity Energy",
    "Hot_Water_Loop_Central_Air_Source_Heat_Pump Electricity Consumption",
    "Boiler Electricity Energy",
    "Water Heater NaturalGas Energy",
    "Water Heater Electricity Energy",
    "Cooling Coil Water Heating Electricity Energy",
)
HOT_WATER_EXTRA_OUTPUTS: Tuple[str, ...] = (
    "Water Use Equipment Heating Energy",
)
FAN_ELECTRIC_EXTRA_OUTPUTS: Tuple[str, ...] = (
    "Zone Ventilation Fan Electricity Energy",
    "Fan Electricity Energy",
    "Cooling Tower Fan Electricity Energy",
)
PUMP_ELECTRIC_EXTRA_OUTPUTS: Tuple[str, ...] = (
    "Pump Electricity Energy",
)

ENERGY_OUTPUTS: Dict[
    EnergyResultName,
    Tuple[str, ...]
] = {
    EnergyResultName.COOLING: _merge_outputs(
        LoadBalance.COOLING,
        COOLING_EXTRA_OUTPUTS,
    ),
    EnergyResultName.HEATING: _merge_outputs(
        LoadBalance.HEATING,
        HEATING_EXTRA_OUTPUTS,
    ),
    EnergyResultName.LIGHTING: _as_outputs(LoadBalance.LIGHTING),
    EnergyResultName.ELECTRIC_EQUIP: _as_outputs(LoadBalance.ELECTRIC_EQUIP),
    EnergyResultName.GAS_EQUIP: _as_outputs(LoadBalance.GAS_EQUIP),
    EnergyResultName.PROCESS: _as_outputs(LoadBalance.PROCESS),
    EnergyResultName.HOT_WATER: _merge_outputs(
        LoadBalance.HOT_WATER,
        HOT_WATER_EXTRA_OUTPUTS,
    ),
    EnergyResultName.FAN_ELECTRIC: FAN_ELECTRIC_EXTRA_OUTPUTS,
    EnergyResultName.PUMP_ELECTRIC: PUMP_ELECTRIC_EXTRA_OUTPUTS,
    EnergyResultName.PEOPLE_GAIN: _as_outputs(LoadBalance.PEOPLE_GAIN),
    EnergyResultName.SOLAR_GAIN: _as_outputs(LoadBalance.SOLAR_GAIN),
    EnergyResultName.INFIL_GAIN: _as_outputs(LoadBalance.INFIL_GAIN),
    EnergyResultName.INFIL_LOSS: _as_outputs(LoadBalance.INFIL_LOSS),
    EnergyResultName.VENT_LOSS: _as_outputs(LoadBalance.VENT_LOSS),
    EnergyResultName.VENT_GAIN: _as_outputs(LoadBalance.VENT_GAIN),
    EnergyResultName.NAT_VENT_GAIN: _as_outputs(LoadBalance.NAT_VENT_GAIN),
    EnergyResultName.NAT_VENT_LOSS: _as_outputs(LoadBalance.NAT_VENT_LOSS),
}

# One plain name each, not a tuple: only then does Ladybug mark the data with
# "Surface", which is needed to match it to the faces of a model.
FACE_OUTPUTS: Dict[FaceResultName, str] = {
    FaceResultName.FACE_INDOOR_TEMP: "Surface Inside Face Temperature",
    FaceResultName.FACE_OUTDOOR_TEMP: "Surface Outside Face Temperature",
}
OPAQUE_ENERGY_FLOW_OUTPUT = LoadBalance.OPAQUE_ENERGY_FLOW
WINDOW_LOSS_ENERGY_OUTPUT = LoadBalance.WINDOW_LOSS
WINDOW_GAIN_ENERGY_OUTPUT = LoadBalance.WINDOW_GAIN

COMFORT_OUTPUTS: Dict[ComfortResultName, str] = {
    ComfortResultName.OPER_TEMP: "Zone Operative Temperature",
    ComfortResultName.AIR_TEMP: "Zone Mean Air Temperature",
    ComfortResultName.RAD_TEMP: "Zone Mean Radiant Temperature",
    ComfortResultName.REL_HUMIDITY: "Zone Air Relative Humidity",
    ComfortResultName.UNMET_HEAT: "Zone Heating Setpoint Not Met Time",
    ComfortResultName.UNMET_COOL: "Zone Cooling Setpoint Not Met Time",
}
