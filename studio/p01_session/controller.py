"""One in-process Studio controller per local server. Readings only leave via next()."""
from threading import Condition, RLock
from time import monotonic_ns
from copy import deepcopy
from p02_adapter import P02Plant, MODEL_ID
from cpu_adapter import Expected, validate, SCOPE, CLOCK, TTL_NS, STEP, integer

NATIVE = 'B25_R3_WARM_FIXED_LOAD_TRANSIENT_ABA_15'
class Fault(Exception):
    def __init__(self, code, http=409):
        self.code, self.http = code, http
        super().__init__(code)

def require(cond, code, http=409):
    if not cond:
        raise Fault(code, http)

def blank(status, **more):
    return dict(status=status, fresh=False, sample=None, native_started=False, **more)

class Studio:
    def __init__(self):
        self.cv = Condition(RLock())
        self.device = self.run = None
        self.rev = 0
        self._reset('IDLE')

    def _reset(self, state):
        self.state = state
        self.expected = self.first = self.receipt = None

    def _terminal(self, producer, reason):
        if producer is self.device:
            self._reset(reason)
            self.device = None
            self.cv.notify_all()

    def _publish(self, producer, row):
        # Called under the shared producer lock. Never substitute a later snapshot.
        if producer is not self.device:
            return
        if self.state in ('APPLIED','READY'):
            self._expire()
        if self.state not in ('OPENING','QUEUED'):
            return
        validate(self.expected, row, monotonic_ns())
        self.first = row
        self.receipt = deepcopy(row['last_apply'])
        self.state = 'APPLIED' if self.rev else 'READY'
        self.cv.notify_all()

    def _expire(self):
        if self.first is not None and monotonic_ns()-self.first['observed_monotonic_ns'] > TTL_NS:
            self._reset('NO_FRESH')
            self.cv.notify_all()

    def _base(self, status=None):
        return blank(status or self.state, run_id=self.run, revision=self.rev, source=SCOPE,
                     native_ecu=False, model_source_sha256=MODEL_ID, clock=CLOCK)

    def _match(self, body, fields):
        require(type(body) is dict and set(body)==set(fields.split()), 'BAD_REQUEST',400)
        require(self.run is not None and body['run_id']==self.run, 'RUN_MISMATCH')
        if 'revision' in fields.split():
            require(integer(body['revision']) and body['revision']==self.rev, 'REVISION_MISMATCH')
        self._expire()

    def handle(self, route, body):
        with self.cv:
            if route=='open':
                require(type(body) is dict and set(body)=={'profile'}, 'PROFILE_REQUIRED',400)
                if body['profile'] in ('native',NATIVE):
                    return 409, blank('BLOCKED_NATIVE_PROFILE',run_id=None,source=None,
                        reason='0E1_FIXED_LOAD_0_AIR_20',profile=NATIVE,profile_confirmed=False)
                require(body['profile']=='model','UNKNOWN_PROFILE',400)
                require(self.device is None,'ALREADY_OPEN')
                device = P02Plant(self.cv, self._publish, self._terminal)
                self.device = device
                self.rev = 0
                self._reset('OPENING')
                try:
                    self.run = device.open_model()
                except Exception:
                    device.clear('HOLD')
                    raise Fault('MODEL_OPEN_FAILED',503)
                self.expected = Expected(self.run,0,0,0,20,None)
                return 201,self._base()
            if route in ('state','close'):
                self._match(body,'run_id')
                if route=='close' and self.device is not None:
                    self.device.close_model()
                return 200,self._base()
            if route=='input':
                self._match(body,'run_id revision field value')
                require(self.device is not None,'SESSION_ENDED')
                require(self.state in ('CONSUMED','NO_FRESH'),'RESULT_PENDING')
                require(type(body['field']) is str and type(body['value']) is int,'TYPED_INPUT_ONLY',400)
                try:
                    q = self.device.queue(self.run,body['field'],body['value'],self.rev)
                except ValueError as exc:
                    raise Fault(str(exc))
                self.rev = q['sequence']
                controls = self.device.knobs.public()
                controls[q['field']] = q['value']
                self.expected = Expected(self.run,self.rev,q['apply_model_tick'],
                    controls['load_pct'],controls['air_c'],deepcopy(q))
                self.state = 'QUEUED'
                return 202,{**self._base(), 'queue':q}
            require(route in ('applied','next'),'NO_ROUTE',404)
            self._match(body,'run_id revision')
            if route=='applied':
                require(self.rev>0,'BASELINE_HAS_NO_INPUT')
            elif self.rev:
                require(self.state not in ('QUEUED','APPLIED'),'CONFIRM_APPLICATION_FIRST')
            if self.state in ('OPENING','QUEUED'):
                old = self.device
                self.cv.wait_for(lambda: self.device is not old or
                                 self.state not in ('OPENING','QUEUED'),timeout=1.0)
                self._match(body,'run_id revision')
                if self.state in ('OPENING','QUEUED'):
                    return 202,self._base()
            require(self.device is not None,'SESSION_ENDED')
            if self.first is None:
                return 200,self._base('NO_FRESH')
            if route=='applied':
                self.state = 'READY'
                return 200,{**self._base('APPLIED'), 'applied':True,'receipt':deepcopy(self.receipt)}
            require(self.state=='READY','NOT_READY')
            try:
                age = validate(self.expected,self.first,monotonic_ns())
            except ValueError:
                self._reset('NO_FRESH')
                return 200,self._base()
            answer = {**self._base('FRESH_MODEL'), 'fresh':True, 'sample':self.first,
                      'age_ns_at_delivery':age, 'ttl_ns':TTL_NS, 'access_pc':None}
            self._reset('CONSUMED')
            return 200,answer
