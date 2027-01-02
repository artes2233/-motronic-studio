"""Documented ordinary watchdog comparison, explicitly NOT 87C196KN.

Intel 272258-002 (8XC196KQ/KR/KS/KT, Jx, CA), section 13.5.4;
Intel 272181-003 (8XC196MC/MD/MH), section 13.6.5 and Table 13-3.
No CPU connectivity, KN register response, command execution or authentication.
"""
from dataclasses import dataclass
from enum import Enum


class DocumentedPart(Enum):
    KX_JX_CA = "KX_JX_CA_272258_002"
    MH = "MH_272181_003"


@dataclass(frozen=True)
class Event:
    outcome: str
    period_states: int | None
    remaining_states: int | None


class Watchdog:
    """State-count model for two documented comparators only.

    Explicit reset WDE state (0 => watchdog active immediately) and already
    elapsed device state times must be supplied by a caller. Nothing infers
    those inputs from a KN image. Reads and adjacent-cycle timing are not
    modeled. No reset output other than a latched model expiration.
    """
    FIXED_PERIOD = 65_536
    PROGRAMMABLE = {0xE1: 65_536, 0xA1: 131_072, 0x61: 262_144, 0x21: 524_288}

    def __init__(self, part, *, wde):
        if not isinstance(part, DocumentedPart):
            raise ValueError("no documented exact watchdog model for that part")
        if type(wde) is not bool:
            raise ValueError("explicit conditional reset WDE required")
        self.part = part
        self.reset(wde=wde)

    def reset(self, *, wde):
        if type(wde) is not bool:
            raise ValueError("explicit conditional reset WDE required")
        self.period = self.FIXED_PERIOD if not wde else None
        self.remaining = self.period
        self.await_second = False
        self.expired = False

    def _event(self, outcome):
        return Event(outcome, self.period, self.remaining)

    def advance(self, states):
        if type(states) is not int or states < 0:
            raise ValueError("nonnegative integral state times required")
        if self.expired:
            return self._event("RESET_LATCHED")
        if self.remaining is None:
            return self._event("INACTIVE")
        if states >= self.remaining:
            self.remaining = 0
            self.await_second = False
            self.expired = True
            return self._event("MODEL_WATCHDOG_EXPIRY")
        self.remaining -= states
        return self._event("COUNTING")

    def sequence_interrupted(self):
        """An intervening interrupt or unqualified write breaks the pair."""
        self.await_second = False

    def write(self, address, value):
        if type(address) is not int or address != 0x0A:
            raise ValueError("only ordinary WATCHDOG byte write at 0x0A modeled")
        if type(value) is not int or not 0 <= value <= 255:
            raise ValueError("exact byte required")
        if self.expired:
            return self._event("RESET_LATCHED")
        if not self.await_second:
            self.await_second = value == 0x1E
            return self._event("WAIT_SECOND" if self.await_second else "NO_VALID_PAIR")
        self.await_second = False
        periods = ({0xE1: self.FIXED_PERIOD} if self.part is DocumentedPart.KX_JX_CA
                   else self.PROGRAMMABLE)
        period = periods.get(value)
        if period is None:
            # No valid clear; the already active timer retains its deadline.
            return self._event("NO_VALID_PAIR")
        self.period = self.remaining = period
        return self._event("DOCUMENTED_MODEL_RELOAD")
