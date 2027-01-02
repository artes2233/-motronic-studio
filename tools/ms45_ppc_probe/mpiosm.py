"""Isolated MPC555 MIOS1 parallel I/O logic; no MS45 board mapping.

MPC555UM §§15.8.1.1, 15.13.1, fig15-7, tables 15-3/25/26/27.
An output's drive request is NOT a measured pad level. A data read is
available only for current, explicitly observed GPIO pads; alternate-function
and unobserved pads remain unknown. No arbitrary fill/CPU binding/ROM execution.
"""
from dataclasses import dataclass
from enum import Enum

DR = 0x00306100
DDR = 0x00306102
TPCR = 0x00306800
ALL = 0xffff
VF_MASK = 0x0007  # D[0:2]
VFLS_MASK = 0x0018  # D[3:4]


class Unavailable(ValueError):
    pass


class Silicon(Enum):
    UNKNOWN = "UNKNOWN"
    K62N_OR_LATER_CONDITIONAL = "K62N_OR_LATER_CONDITIONAL"


def word(value):
    if type(value) is not int or not 0 <= value <= ALL:
        raise ValueError("expected unsigned 16-bit word")
    return value


@dataclass(frozen=True)
class KnownBits:
    value: int
    known: int

    def __post_init__(self):
        word(self.value)
        word(self.known)
        if self.value & ~self.known:
            raise ValueError("unknown bits must not carry hidden values")

    def exact(self):
        if self.known != ALL:
            raise Unavailable(f"unknown pad bits: {ALL ^ self.known:#06x}")
        return self.value


class MPIOSM:
    """One component, ideal steady-state 16-bit bus/pad interface.

    Bit n is Dn (1 << n for the conventional numeric representation).
    CPU address/width checks are intentionally limited to these documented
    halfword registers. Factory test, other registers, teardowns, pull-ups,
    electrical timing and alternate-function logic are not modeled.
    """
    def __init__(self, silicon=Silicon.UNKNOWN):
        if type(silicon) is not Silicon:
            raise ValueError("expected explicit silicon class")
        self.silicon = silicon
        self.revision = 0
        self.reset()

    def reset(self):
        # TPCR/DDR reset to zero. DR reset bits are undefined.
        self.direction = 0
        self.pinmux = 0
        self.latch = KnownBits(0, 0)
        self._invalidate()

    def _invalidate(self):
        self.revision += 1
        self._pad = KnownBits(0, 0)
        self._epoch = object()

    @property
    def gpio_mask(self):
        alternate = (VF_MASK if self.pinmux & 2 else 0) | (
            VFLS_MASK if self.pinmux & 1 else 0)
        return ALL ^ alternate

    @property
    def drive_mask(self):
        """Only GPIO output-mode pads have a drive intent from this block."""
        return self.direction & self.gpio_mask

    @property
    def drive(self):
        known = self.drive_mask & self.latch.known
        return KnownBits(self.latch.value & known, known)

    @property
    def observation_epoch(self):
        """Opaque local token: distinct across instances and state changes."""
        return self._epoch

    def observe_pads(self, sample: KnownBits, epoch):
        """Supply explicit external pad observation, not defaults.

        A direction/mux/data change or reset invalidates previous observations.
        The opaque token must match this instance and its current state.
        It is not a substitute for physical hardware/measurement provenance.
        The production CPU probe does not call this API.
        """
        if type(sample) is not KnownBits:
            raise ValueError("expected explicit KnownBits pad observation")
        if epoch is not self._epoch:
            raise Unavailable("stale or foreign GPIO observation")
        self._pad = sample
        # Rotate after each accepted sample as well: a previously captured
        # read intent is no longer current even without a register write.
        self._epoch = object()

    def _reg(self, addr, width):
        if type(width) is not int or width != 2 or type(addr) is not int or addr not in (DR, DDR, TPCR):
            raise Unavailable("unsupported MPIOSM register or width")
        return addr

    def read_bits(self, addr, width=2):
        reg = self._reg(addr, width)
        if reg == DDR:
            return KnownBits(self.direction, ALL)
        if reg == TPCR:
            return KnownBits(self.pinmux, ALL)
        # The input path samples the pad; even a known output latch does not
        # prove an external logic level. Alternate functions are unmodeled.
        known = self._pad.known & self.gpio_mask
        return KnownBits(self._pad.value & known, known)

    def read16(self, addr, width=2):
        return self.read_bits(addr, width).exact()

    def write16(self, addr, value, width=2):
        reg, value = self._reg(addr, width), word(value)
        if reg == TPCR:
            if value & ~3:
                raise Unavailable("factory-test/reserved TPCR write is not modeled")
            # NXP AN2000 §4.1.1 and CDR_AR_128: independent VF/VFLS
            # selection is unsafe on early masksets; K62N onward fixed it.
            # Until maskset is qualified, admit only combined modes.
            if value in (1, 2) and self.silicon is Silicon.UNKNOWN:
                raise Unavailable("split VF/VFLS mode unqualified for unknown maskset")
        if reg == DDR:
            self.direction = value
        elif reg == DR:
            self.latch = KnownBits(value, ALL)
        else:
            self.pinmux = value
        self._invalidate()


@dataclass(frozen=True)
class ReadIntent:
    """Captured halfword observation, not permission to continue native CPU."""
    address: int
    bits: KnownBits
    _port: MPIOSM
    _epoch: object

    def _current(self):
        if self._epoch is not self._port.observation_epoch:
            raise Unavailable("stale GPIO read intent")

    def require_complete(self):
        """Ordinary component-level read; unknown bits cannot become zero."""
        self._current()
        return self.bits.exact()

    def report(self):
        # Do not report a numeric value for an incomplete observation.
        self._current()
        return {
            "address": hex(self.address),
            "width": 2,
            "known_mask": f"0x{self.bits.known:04x}",
            "missing_mask": f"0x{ALL ^ self.bits.known:04x}",
            "value": self.bits.value if self.bits.known == ALL else None,
        }


def observe_halfword(port, address, width=2):
    """Inspect the common functional halfword interface.

    The exact ROM probe uses this to report boundaries only; synthetic
    component tests may consume its exact observation as a halfword.
    """
    if type(port) is not MPIOSM:
        raise ValueError("expected MPIOSM component")
    return ReadIntent(address, port.read_bits(address, width), port, port.observation_epoch)
