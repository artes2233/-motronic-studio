"""Standalone MC68336/376 periodic interrupt timer model.

Source: Motorola/NXP MC68336/376 User's Manual rev 15 Oct 2000,
§5.4.6–5.4.8 and D.2.13–14. Explicit reference edges, not actual ECU clock.
No CPU attachment, interrupt acknowledgement, transport or engine output.
"""
from dataclasses import dataclass
from fractions import Fraction

PICR = 0x22
PITR = 0x24


def natural(n):
    return type(n) is int and n >= 0


@dataclass(frozen=True)
class Clock:
    """Caller-supplied scenario, not inferred from a ROM or SYNCR register."""
    pll: bool
    reference_hz: int

    def __post_init__(self):
        if type(self.pll) is not bool or not natural(self.reference_hz) or not self.reference_hz:
            raise ValueError("explicit MODCLK mode and positive reference Hz required")

    def prescaler_edges(self, pitr):
        if not natural(pitr) or pitr > 0x1FF:
            raise ValueError("unsupported PITR bits")
        return (128 if self.pll else 1) * (512 if pitr & 0x100 else 1) * 4

    def period_edges(self, pitr):
        return self.prescaler_edges(pitr) * (pitr & 0xFF)

    def period_seconds(self, pitr):
        edges = self.period_edges(pitr)
        return Fraction(edges, self.reference_hz) if edges else None


@dataclass(frozen=True)
class Expirations:
    count: int
    first_edge: int | None
    last_edge: int | None
    request_level: int | None
    vector: int | None
    mask_eligible: bool | None


class Pit:
    """Bounded, deterministic edge-domain timer.

    Reference-edge zero is caller-defined at starting the timer. This is
    not evidence for sub-prescaler phase or cycle-accurate physical writes.
    Only word supervisor-data accesses at the supplied SIM window are
    modeled. Clock-source changes and active PTP changes are rejected.
    Expirations are counts, never CPU-delivered or acknowledged interrupts.
    """

    def __init__(self, clock: Clock, sim_base: int):
        if not isinstance(clock, Clock):
            raise ValueError("explicit clock required")
        if sim_base not in (0xFFFA00, 0x7FFA00):
            raise ValueError("explicit SIM mapping required")
        self.clock = clock
        self.base = sim_base
        self.reset()

    def reset(self):
        self.picr = 0x000F
        self.pitr = 0 if self.clock.pll else 0x100
        self.edge = 0
        self.remaining = 0

    def _offset(self, address, *, width, supervisor_data):
        if not natural(address) or type(width) is not int or width != 2 or supervisor_data is not True:
            raise ValueError("only supervisor-data word accesses qualified")
        off = address - self.base
        if off not in (PICR, PITR):
            raise ValueError("unmodeled register or SIM window")
        return off

    def read(self, address, *, width=2, supervisor_data=True):
        off = self._offset(address, width=width, supervisor_data=supervisor_data)
        return self.picr if off == PICR else self.pitr

    def write(self, address, value, *, width=2, supervisor_data=True):
        off = self._offset(address, width=width, supervisor_data=supervisor_data)
        limit = 0x7FF if off == PICR else 0x1FF
        if not natural(value) or value > limit:
            raise ValueError("unqualified reserved bits")
        if off == PICR:
            self.picr = value
            return
        # Hardware says an updated modulus is loaded at completion of the
        # current count. An active prescale or zero/disable transition has
        # no separately qualified boundary in this restricted model.
        if self.remaining and ((self.pitr ^ value) & 0x100 or not value & 0xFF):
            raise ValueError("active prescaler/disable phase not modeled")
        self.pitr = value
        if not self.remaining:
            self.remaining = self.clock.period_edges(self.pitr)

    def advance(self, reference_edges, *, cpu_mask):
        if not natural(reference_edges) or not natural(cpu_mask) or cpu_mask > 7:
            raise ValueError("integer nonnegative reference-edge count and CPU mask 0..7 required")
        start = self.edge
        self.edge += reference_edges
        if not self.remaining:
            return Expirations(0, None, None, None, None, None)
        if reference_edges < self.remaining:
            self.remaining -= reference_edges
            return Expirations(0, None, None, None, None, None)
        first = start + self.remaining
        reload = self.clock.period_edges(self.pitr)
        elapsed = self.edge - first
        count = 1 + elapsed // reload
        last = first + (count - 1) * reload
        self.remaining = reload - elapsed % reload
        level = (self.picr >> 8) & 7
        if not level:
            return Expirations(count, first, last, None, None, None)
        # Regular mask comparison only. Level 7 recognition/acknowledge
        # and actual CPU interrupt coalescing are intentionally unmodeled.
        return Expirations(
            count, first, last, level, self.picr & 0xFF,
            level > cpu_mask if level < 7 else None,
        )
