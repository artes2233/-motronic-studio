"""Separate exact-R3 warm-start host plant candidate. No worker, device, transport or RAM API."""
import copy
import re
import threading
from dataclasses import asdict, dataclass

N, T0, GAP, LEAD = 120, 20_000_000, 2_000_000, 320_000
SCOPE = "STOCK_B25_R3_HOST_PLANT_ONLY"
class Refusal(ValueError): pass
def require(ok, message):
    if not ok: raise Refusal(message)
def integer(x, lo, hi): return type(x) is int and lo <= x <= hi

@dataclass(frozen=True)
class Controls:
    pedal_permille: int = 0
    brake_permille: int = 0
    ambient_deci_c: int = 200
    starter: bool = False

    @classmethod
    def parse(cls, x):
        require(type(x) is dict and set(x) == set(cls.__dataclass_fields__), "CONTROL_FIELDS")
        require(integer(x["pedal_permille"], 0, 1000) and integer(x["brake_permille"], 0, 1000)
                and integer(x["ambient_deci_c"], -300, 500) and type(x["starter"]) is bool, "CONTROL_RANGE")
        return cls(**x)

class Mailbox:
    """One pending command; its slot is immutable. Commit means host step, not native echo."""
    def __init__(self, run_id):
        require(type(run_id) is str and re.fullmatch(r"[0-9a-f]{32}", run_id), "RUN_ID")
        self.run_id = run_id
        self.lock = threading.RLock()
        self.slot = self.seq = self.starter_slots = 0
        self.controls = Controls()
        self.pending = self.last = self.host = None
        self.closed = False

    def next_tick(self):
        return None if self.closed or self.slot >= N else T0 + self.slot * GAP - LEAD

    def stage(self, request):
        with self.lock:
            require(not self.closed and self.slot < N, "NOT_OPEN")
            require(type(request) is dict and set(request) == {"run_id","seq","target_tick","controls"}, "REQUEST_FIELDS")
            require(request["run_id"] == self.run_id, "FOREIGN_RUN")
            seq, tick = request["seq"], request["target_tick"]
            require(integer(seq, 1, N) and integer(tick, T0-LEAD, T0+(N-1)*GAP-LEAD), "REQUEST_RANGE")
            c = Controls.parse(request["controls"])
            item = (seq, tick, c)
            if self.last and seq == self.last[0]:
                require(item == self.last, "SEQ_CONFLICT")
                return self._state("STAGED" if self.pending else "HOST_STEP_ALREADY_RECORDED", seq, tick)
            require(seq == self.seq+1, "STALE_OR_GAP")
            require(self.pending is None, "ONE_PENDING")
            require(tick == self.next_tick(), "NOT_NEXT_BOUNDARY")
            self.seq, self.pending, self.last = seq, item, item
            return self._state("STAGED", seq, tick)

    def _state(self, state, seq, tick):
        return {"scope":SCOPE,"run_id":self.run_id,"state":state,"seq":seq,
                "target_tick":tick,"native_applied":False}

    def apply_host(self, slot, request_tick, step):
        with self.lock:
            require(not self.closed and self.slot < N, "NOT_OPEN")
            require(integer(slot, 0, N-1) and slot == self.slot and type(request_tick) is int
                    and request_tick == self.next_tick()+LEAD, "PLANT_BOUNDARY")
            tick = self.next_tick()
            seq, c = (self.pending[0], self.pending[2]) if self.pending else (self.seq,self.controls)
            starter_slots = self.starter_slots+1 if c.starter else 0
            effective_starter = c.starter and starter_slots <= 12
            model = dict(throttle_percent=c.pedal_permille/10, load_percent=c.brake_permille/10,
                         intake_ambient_model_c=c.ambient_deci_c/10, starter=effective_starter)
            try:
                row = step(model)
                require(type(row) is dict and row["slot"] == slot and row["scheduled_model_input_tick"] == tick
                        and row["model_controls"] == model, "PLANT_ECHO_MISMATCH")
            except Exception:
                self.close()
                raise
            self.starter_slots, self.controls = starter_slots, c
            self.pending, self.slot = None, self.slot+1
            self.host = {**self._state("HOST_PLANT_STEP",seq,tick),"slot":slot,
                         "host_plant_tick":tick,"actual_native_tick":None,
                         "requested":asdict(c),"effective":model,"sample":copy.deepcopy(row)}
            return copy.deepcopy(row)

    def status(self, run_id):
        with self.lock:
            require(run_id == self.run_id, "FOREIGN_RUN")
            return {"scope":SCOPE,"run_id":self.run_id,"closed":self.closed,
                    "next_target_tick":self.next_tick(),
                    "next_seq":self.seq+1 if self.next_tick() is not None and not self.pending else None,
                    "pending":self._state("STAGED",*self.pending[:2]) if self.pending else None,
                    "host":copy.deepcopy(self.host),"diagnostic_quality":"UNKNOWN"}

    def close(self):
        with self.lock:
            self.closed=True
            self.pending=self.host=None

def candidate_plant(exact_r3_plant_class):
    """A separate subclass. Call with exact R3 Plant after ordinary admission; do not alter it."""
    class InteractiveHostPlant(exact_r3_plant_class):
        def __init__(self, mailbox, *, feedback=True):
            super().__init__(feedback, "warm_start")
            self.mailbox = mailbox
            self._manual = None

        def phase(self, i):
            if self._manual is None:
                # static_boot reads ambient; it does not enqueue a starter from this tuple.
                return ("MODEL_WARM_BOOT_NO_CONTROL", 0, 0, 20, False)
            c = self._manual
            return ("OPERATOR_MODEL_ONLY", c["throttle_percent"], c["load_percent"],
                    c["intake_ambient_model_c"], c["starter"])

        def advance(self, i, t_request):
            def step(c):
                self._manual=c
                try: return super(InteractiveHostPlant, self).advance(i,t_request)
                finally: self._manual=None
            return self.mailbox.apply_host(i,t_request,step)
    return InteractiveHostPlant
