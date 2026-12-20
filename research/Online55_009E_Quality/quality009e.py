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
        self.last_view = None

    def _invalidate(self, state):
        self.previous = self.last_view = None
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
        if self.previous is not None:
            ep, received, prior = self.previous
            if identity == (ep, received):
                return self.last_view  # idempotent, not another edge
            change = raw ^ prior if ep == obs.epoch and obs.received > received and obs.received-received <= max_age else None
        else:
            change = None
        self.previous = (obs.epoch, obs.received, raw)
        self.last_view = View009e('FRESH',obs.received,raw,change)
        return self.last_view
