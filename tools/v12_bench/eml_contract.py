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
ROLES=(
    Role("pedal_position",None,"X6004",(7,),"IN","POSITION"),
    Role("coolant_temperature",None,"X6004",(45,),"IN","TEMPERATURE"),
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
