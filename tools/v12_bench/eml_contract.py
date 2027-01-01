"""Read-only role inventory from BMW ETM, not an electrical/CPU adapter."""
from dataclasses import dataclass
from typing import Optional

@dataclass(frozen=True)
class Role:
    name: str
    bank: Optional[int]
    connector: str
    terminals: tuple[int,...]
    direction: str
    units: str
    cpu_address: None = None
    value: None = None
    status: str = "DOCUMENTED_ENDPOINT_UNMAPPED"

# E31 1990 German ETM 1270.1-A-17 and E32 1991 EML (1.7) 1375-09
# independently distinguish ti1 and ti2. The English E31 1994 table prints
# 1-6 for both 49/50; don't use that duplicated label.
# 1994 E31 German ETM 1270.1-a/b/c additionally lists supplies, returns,
# independent A/C request and compressor state, and X6004/54 clutch.
ROLES=(
    Role("pedal_position",None,"X6004",(7,),"IN","POSITION"),
    Role("coolant_temperature",None,"X6004",(45,),"IN_OUT","TEMPERATURE"),
    Role("pedal_reference",None,"X6004",(9,),"OUT","5V_NOMINAL_REFERENCE"),
    Role("pedal_sensor_return",None,"X6004",(2,),"RETURN","ELECTRONIC_GROUND"),
    Role("throttle_reference_1",1,"X6004",(12,),"OUT","5V_NOMINAL_REFERENCE"),
    Role("throttle_reference_2",2,"X6004",(11,),"OUT","5V_NOMINAL_REFERENCE"),
    Role("throttle_sensor_return_1",1,"X6004",(26,),"RETURN","ELECTRONIC_GROUND"),
    Role("throttle_sensor_return_2",2,"X6004",(10,),"RETURN","ELECTRONIC_GROUND"),
    Role("throttle_power_return_1",1,"X6004",(14,),"RETURN","POWER_GROUND"),
    Role("throttle_power_return_2",2,"X6004",(30,),"RETURN","POWER_GROUND"),
    Role("main_relay_supply_1",1,"X6004",(18,),"IN","SUPPLY_VOLTAGE"),
    Role("main_relay_supply_2",2,"X6004",(36,),"IN","SUPPLY_VOLTAGE"),
    Role("ac_compressor_engaged",None,"X6004",(41,),"IN","SWITCH_OBSERVATION"),
    Role("ac_request",None,"X6004",(44,),"IN","SWITCH_OBSERVATION"),
    Role("speed_signal",None,"X6004",(8,),"IN","PULSE_OBSERVATION"),
    Role("park_neutral",None,"X6004",(42,),"IN","SWITCH_OBSERVATION"),
    Role("clutch_s70_1994",None,"X6004",(54,),"IN","SWITCH_OBSERVATION_1994"),
    Role("throttle_feedback_1",1,"X6004",(27,),"IN","POSITION"),
    Role("throttle_feedback_2",2,"X6004",(28,),"IN","POSITION"),
    Role("engine_speed_from_dme1",1,"X6004",(47,),"IN","TD_SIGNAL"),
    Role("injection_signal_1",1,"X6004",(49,),"IN","TI_SIGNAL"),
    Role("injection_signal_2",2,"X6004",(50,),"IN","TI_SIGNAL"),
    Role("throttle_drive_1",1,"X6004",(17,35),"OUT","ACTUATOR_UNMAPPED"),
    Role("throttle_drive_2",2,"X6004",(16,34),"OUT","ACTUATOR_UNMAPPED"),
)
def native_inventory():
    # Values remain unavailable until exact circuit and MCU mapping exist.
    # No method for writing to these endpoints or injecting fixture values.
    return ROLES
