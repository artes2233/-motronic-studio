"""Lease-bound observation quality; not a bus driver or edge counter."""
from dataclasses import dataclass
from ownership import Mode

@dataclass(frozen=True)
class View009e:
    state: str
    received: int | None = None
    raw: int | None = None
    observed_changed_mask: int | None = None

class Monitor009e:
    """A change is between received samples only. Unknown/stale breaks continuity."""
    def __init__(self, switch, lease):
        if lease.mode is not Mode.ONLINE_READ_ONLY:
            raise ValueError("online lease required")
        self.switch, self.lease = switch, lease
        self.previous = None
        self.pair = None

    def _invalidate(self, state):
        self.previous = self.pair = None
        return View009e(state)

    def read(self, t, *, max_age):
        if self.switch.phase != 'INTERNAL' or self.switch._lease is not self.lease:
            return self._invalidate('UNKNOWN')
        # No bypass of ownership, epoch/fence checks or native parser.
        from ownership import OwnershipError
        try:
            state, obs = self.switch.read(self.lease,t,'flag_byte_009e',max_age)
        except OwnershipError:
            return self._invalidate('UNKNOWN')
        if state != 'FRESH' or obs is None:
            return self._invalidate(state)
        identity = (obs.epoch, obs.received)
        raw = obs.values['raw_009e'].value
        # Remember the last candidate pair, not the answer conditioned on a
        # previous caller's age budget. Duplicate identity is not a new sample.
        if self.previous is None or identity != self.previous[:2]:
            self.pair = None
            if self.previous is not None:
                ep, received, prior = self.previous
                if ep == obs.epoch and obs.received > received:
                    self.pair = (obs.received - received, raw ^ prior)
            self.previous = (obs.epoch, obs.received, raw)
        change = None
        if self.pair is not None and self.pair[0] <= max_age:
            change = self.pair[1]
        return View009e('FRESH',obs.received,raw,change)
