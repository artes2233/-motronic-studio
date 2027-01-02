"""M70 model-only common-shaft reference-wheel geometry and tooth passages.

Two pickups are documented physically, and 58 teeth + two missing are known.
No measured pickup-to-TDC phase, electrical waveform or CPU-facing adapter is
provided. Each model pickup's slot-0 angle must be declared by the caller.
"""
from dataclasses import dataclass
from math import floor, isfinite, sqrt

SLOT_DEG = 6.0
SLOTS = 60
TEETH = 58
EPS_DEG = 1e-8


def _number(value):
    return type(value) in (int, float) and isfinite(value)


@dataclass(frozen=True)
class Motion:
    """Constant acceleration model segment, possibly stopping within dt."""
    old_deg: float
    old_dps: float
    accel_dps2: float
    dt: float
    def __post_init__(self):
        if not all(_number(x) for x in (self.old_deg, self.old_dps, self.accel_dps2, self.dt)):
            raise ValueError("finite kinematics required")
        if self.old_deg < 0 or self.old_dps < 0 or self.dt <= 0:
            raise ValueError("forward shaft and positive clock required")
    @property
    def active_dt(self):
        if self.accel_dps2 < 0:
            return min(self.dt, self.old_dps / -self.accel_dps2)
        return self.dt
    @property
    def end_dps(self):
        return max(0., self.old_dps + self.accel_dps2 * self.active_dt)
    @property
    def end_deg(self):
        return self.old_deg + .5 * (self.old_dps + self.end_dps) * self.active_dt
    def time_at(self, angle):
        """Seconds since segment begin, not a rounded ECU time tick."""
        if not _number(angle) or angle < self.old_deg-EPS_DEG or angle > self.end_deg+EPS_DEG:
            raise ValueError("angle outside segment")
        delta = min(max(0., angle-self.old_deg), self.end_deg-self.old_deg)
        if delta == 0:
            return 0.
        # Stable rationalized positive root of angle = v*t + a*t²/2.
        disc = max(0., self.old_dps**2 + 2*self.accel_dps2*delta)
        return min(self.active_dt, (2*delta)/(self.old_dps+sqrt(disc)))


def validate_phases(phases):
    if phases is None:
        return
    if type(phases) is not tuple or len(phases)!=2 or any(
            not _number(v) or not 0. <= v < 360. for v in phases):
        raise ValueError("declare two distinct per-bank slot-0 angles in [0,360)")
    if abs(phases[0]-phases[1]) < EPS_DEG or abs(abs(phases[0]-phases[1])-360.) < EPS_DEG:
        raise ValueError("separate pickup positions required")


def validate_availability(available):
    if type(available) is not tuple or len(available)!=2 or any(type(v) is not bool for v in available):
        raise ValueError("two explicit pickup availability booleans required")


def _passages(motion, phase, clock_s):
    if motion.end_deg <= motion.old_deg:
        return []
    # Event ownership: (old_deg, end_deg]. Snap endpoint only within numeric epsilon,
    # so a tooth precisely at a step boundary belongs to the preceding step.
    first = floor((motion.old_deg - phase + EPS_DEG)/SLOT_DEG)+1
    last = floor((motion.end_deg - phase + EPS_DEG)/SLOT_DEG)
    events = []
    for index in range(first,last+1):
        revolution, slot = divmod(index,SLOTS)
        if slot >= TEETH:
            continue
        angle = phase + index * SLOT_DEG
        events.append({"slot":slot,"relative_revolution":revolution,
                       "angle_deg":angle,
                       "time_s":clock_s+motion.time_at(angle),
                       "after_two_missing_slots":slot==0})
    return events


def snapshot(profile, run_id, seq, motion, clock_s, *, phases=None, available=(True,True),
             native_blocked=False):
    """Return detached model metadata; None means unavailable, [] is measured
    *model* absence of a tooth passage within this explicit time interval.
    This is center passage geometry, not VR voltage, pulse level or ECU sync.
    """
    validate_phases(phases)
    validate_availability(available)
    if profile not in ("M70B50","S70B56"):
        raise ValueError("unsupported profile")
    if not isinstance(run_id,str) or not run_id or type(seq) is not int or seq<1:
        raise ValueError("run/sequence required")
    if not isinstance(motion,Motion) or not _number(clock_s) or clock_s<0:
        raise ValueError("shared mechanical interval required")
    if native_blocked:
        base_status = "NATIVE_UNAVAILABLE"
    elif profile != "M70B50":
        base_status = "S70_GEOMETRY_UNCONFIRMED"
    elif phases is None:
        base_status = "MODEL_PHASE_NOT_DECLARED"
    else:
        base_status = "MODEL_DECLARED_PHASE_NOT_CALIBRATED"
    channels=[]
    for bank,enabled in enumerate(available,1):
        phase=None
        passages=None
        status=base_status
        if base_status == "MODEL_DECLARED_PHASE_NOT_CALIBRATED":
            phase=phases[bank-1]
            if enabled:
                passages=_passages(motion,phase,clock_s)
            else:
                status="MODEL_PICKUP_UNAVAILABLE"
        channels.append({"bank":bank,"dme_cylinders":list(range(6*(bank-1)+1,6*bank+1)),
                         "source":status,"model_slot0_deg":phase,"model_tooth_passages":passages,
                         "native_tooth_passages":None,"native_sync":None,"cpu_address":None})
    return {"run_id":run_id,"seq":seq,"source":base_status,
            "wheel_teeth":58 if profile=="M70B50" else None,
            "missing_slots":2 if profile=="M70B50" else None,
            "window_begin_s":clock_s,"window_end_s":clock_s+motion.dt,
            "angle_begin_deg":motion.old_deg,"angle_end_deg":motion.end_deg,
            "stopped_before_window_end":motion.active_dt < motion.dt,
            "native_engine":"NOT_RUN","channels":channels}
