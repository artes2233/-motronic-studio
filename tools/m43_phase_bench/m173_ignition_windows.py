"""Read-only M1.7.3 CPU trace analysis. No ECU commands or electrical feedback."""
from dataclasses import dataclass
from math import expm1, isfinite
from typing import Optional


@dataclass(frozen=True)
class Event:
    run: str
    us: int
    kind: str
    level: int


@dataclass(frozen=True)
class Window:
    release_us: int
    read_us: int
    model_bit: int
    rearm_high_us: int
    rearm_low_us: int

    @property
    def delay_us(self):
        return self.read_us - self.release_us


def inspect(run, events, cutoff_us, end_us):
    """Count releases before cutoff; the rest is observation time only.

    Input must be one ordered recording. An initial rearm preceding the
    first release is not counted. A missing or out-of-order read never
    slides onto another release. Times are integer model microseconds.
    """
    if not run or not 0 < cutoff_us <= end_us:
        raise ValueError("invalid run or bounds")
    order = [('P44_read', None), ('P32_edge', 1), ('P32_edge', 0)]
    last = -1
    pending = []
    result = []
    in_tail = False
    for e in events:
        if e.run != run or type(e.us) is not int or not last < e.us < end_us:
            raise ValueError("mixed run or inconsistent clock")
        last = e.us
        if e.kind not in ('release', 'P44_read', 'P32_edge') or e.level not in (0, 1):
            raise ValueError("invalid sample")
        if e.kind == 'release':
            if pending or not e.level:
                raise ValueError("overlap or invalid release")
            if e.us >= cutoff_us:
                in_tail = True
            else:
                pending = [e]
            continue
        if in_tail:
            continue
        if not pending:
            if not result and e.kind == 'P32_edge':
                continue
            raise ValueError("orphan observation")
        kind, value = order[len(pending)-1]
        if e.kind != kind or (value is not None and e.level != value):
            raise ValueError("read or rearm missing")
        pending.append(e)
        if len(pending) == 4:
            start, read, high, low = pending
            result.append(Window(start.us, read.us, read.level, high.us, low.us))
            pending.clear()
    if pending:
        raise ValueError("truncated observation")
    return result


def linear_primary_a(duration_us: int, winding_v: Optional[float],
                     ohm: Optional[float], mh: Optional[float]):
    """Conditional RL calculation starting from I=0. Never infers spark."""
    if type(duration_us) is not int or duration_us < 0:
        raise ValueError("invalid duration")
    if winding_v is None or ohm is None or mh is None:
        return None
    if not all(isfinite(x) for x in (winding_v, ohm, mh)) or min(ohm,mh)<=0 or winding_v<0:
        raise ValueError("invalid winding parameters")
    return -(winding_v / ohm) * expm1(-duration_us * ohm / (1000 * mh))
