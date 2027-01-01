"""Detached external potentiometer component model.

BMW E31 M70 04/90 diagnostic wiring manual 1270.1A-14/-15 gives
approximate PWG 0.4..4.0 V and DK 4.6..1.0 V (each bank), with 5 V
excitation. Intermediate points are a *linear model*, not measured
factory calibration. The 1994 E31/S70 ETM proves external topology,
not numerical transfer for archive EML 1403274. Never drives an ECU,
delivers XDATA, reports native readings or produces safety states.
"""
from dataclasses import dataclass, asdict
from math import isfinite

@dataclass(frozen=True)
class Potentiometer:
    name: str
    bank: int | None
    reference_pin: int
    signal_pin: int
    return_pin: int
    low_position_v: float
    high_position_v: float

# Names/pins cross-checked by the E31 1994 ETM X6004 (1270.1-a/b).
# Approximate nominal voltages only from M70 April 1990 diagnostic table.
POTS = (
    Potentiometer("pedal_position", None, 9, 7, 2, .4, 4.0),
    Potentiometer("throttle_feedback_1", 1, 12, 27, 26, 4.6, 1.0),
    Potentiometer("throttle_feedback_2", 2, 11, 28, 10, 4.6, 1.0),
)

@dataclass(frozen=True)
class Excitation:
    """Specified local terminal-to-terminal stimulus, not a PCB regulator."""
    reference_v: float = 5.
    return_v: float = 0.

def _finite_number(value):
    return type(value) in (int, float) and isfinite(value)

def snapshot(profile, pedal, throttles, *, native_blocked=False, rails=None):
    """Only for detached model display. No MCU/pin transport or analog write."""
    if profile not in ("M70B50", "S70B56"):
        raise ValueError("unknown profile")
    if len(throttles) != 2:
        raise ValueError("exactly two independent DK positions required")
    positions=(pedal,*throttles)
    if not all(_finite_number(v) and 0.<=v<=1. for v in positions):
        raise ValueError("model position must be finite and normalized")
    if rails is None:
        rails=(Excitation(),Excitation(),Excitation())
    if len(rails) != 3 or any(not isinstance(r,Excitation) for r in rails):
        raise ValueError("expected one excitation per external potentiometer")
    rows=[]
    for pot,position,rail in zip(POTS,positions,rails):
        # No assumed actual rail, volts or exact ECU angle for blocked/native S70.
        voltage=None
        excitation=None
        local_position=None
        if native_blocked:
            quality="NATIVE_UNAVAILABLE"
        elif profile=="S70B56":
            quality="S70_TRANSFER_UNCONFIRMED"
            local_position=position
        else:
            local_position=position
            a,b=rail.reference_v,rail.return_v
            if not (_finite_number(a) and _finite_number(b) and a>b and b>=0. and a<=5.5):
                quality="MODEL_EXCITATION_INVALID"
            else:
                # Ideal unloaded voltage divider: scaling with source difference,
                # no extrapolation of position or false claim of BMW diagnostics.
                ratio=(pot.low_position_v+(pot.high_position_v-pot.low_position_v)*position)/5.
                voltage=b+(a-b)*ratio
                excitation=a-b
                quality="MODEL_APPROX_M70_1990_RANGE"
        rows.append({
            "name":pot.name, "bank":pot.bank,
            "connector":"X6004",
            "reference_pin":pot.reference_pin, "signal_pin":pot.signal_pin, "return_pin":pot.return_pin,
            "position_fraction":local_position, "model_voltage_v":voltage,
            "model_excitation_v":excitation, "quality":quality,
            "native_voltage_v":None, "cpu_address":None,
        })
    return rows
