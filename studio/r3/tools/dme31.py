"""Offline-testable read-only K-line profile for the pinned Motronic 405 family.
No UART configuration, no physical wake waveform, no actuator or write API.
Times are monotonic units supplied by transport. A fence is a transport assertion,
not a local integer epoch. An old response re-labelled as current is undetectable.
"""
from dataclasses import dataclass
from decimal import Decimal
from types import MappingProxyType

@dataclass(frozen=True)
class Query:
    command: int
    addr: int = 0
    size: int = 0
    reply: int | None = None

QUERY=MappingProxyType({
    'speed_display':Query(1,0xcd,2,0xfe),
    'load_display':Query(1,0xd2,2,0xfe),
    'speed_display_fd_check':Query(3,0xcd,2,0xfd),
    'load_display_fd_check':Query(3,0xd2,2,0xfd),
    'hlm_adc0':Query(8,0,2,0xfb),
    'airflow_457c':Query(3,0x457c,2,0xfd),
    'speed_4472':Query(3,0x4472,2,0xfd),
    'dtc_first':Query(7,0,5,0xfc),
    'dtc_next':Query(9,0,0,None),
})
# User must explicitly select this compatible 405 family before start. F6 is
# an extra fingerprint check, NOT a unique part-number/coding attestation.
IDENTITIES=frozenset({b'5040021620'})

@dataclass(frozen=True)
class Value:
    value: int|bytes|Decimal
    unit: str
    provenance: str

@dataclass(frozen=True)
class Observation:
    epoch: int
    received: int
    payload: bytes
    values: MappingProxyType

def convert(key,payload):
    p=bytes(payload)
    if key in ('speed_display','speed_display_fd_check'):
        return {'rCD':Value(p[0],'count','stock low register 00CD'),
                'rpm_display':Value(p[0]*40,'1/min','DIOLUM DME31 display; physical RPM not calibrated')}
    if key in ('load_display','load_display_fd_check'):
        return {'D2':Value(p[0],'count','stock low register 00D2'),
                'load_display':Value(Decimal(p[0])*Decimal('0.05'),'ms','DIOLUM DME31 load; not injector duration')}
    if key=='hlm_adc0':
        u=int.from_bytes(p,'big')
        if not 0<=u<=1023: raise ValueError('ADC0 outside verified 10-bit payload')
        return {'adc0':Value(u,'count','stock ADC0 native raw10'),
                'hlm_display':Value(Decimal(u)*Decimal('0.003175')+Decimal('1.899'),'V','DIOLUM DME31 display; electrical voltage not calibrated')}
    if key=='airflow_457c':
        return {'airflow_457c':Value(int.from_bytes(p,'little'),'count','stock raw 457C; no kg/h conversion')}
    if key=='speed_4472':
        return {'speed_4472':Value(int.from_bytes(p,'little'),'count','stock raw 4472; oscillator/physical speed not assumed')}
    return {'dtc_record' if p else 'dtc_cursor_end':Value(p,'bytes','native DTC page, not entire list')}

def wake_policy(*,idle_confirmed=False,independent_raw_cd=None):
    """Use a CURRENT independent input only, never a cached previous session value."""
    if independent_raw_cd is not None:
        if type(independent_raw_cd) is not int or not 0<=independent_raw_cd<=255:raise ValueError('raw CD range')
        if independent_raw_cd>=50: return 'DEFER_HIGH_SPEED'
    return 'START_AT_IDLE' if idle_confirmed is True else 'IDLE_CONFIRMATION_REQUIRED'

class DME31:
    queries=QUERY
    def decode(self,key,payload): return convert(key,payload)
    def __init__(self,tx,*,first_timeout,inter_timeout,profile):
        if profile!='bosch_405_verified_family':raise ValueError('explicit verified profile selection required')
        if min(first_timeout,inter_timeout)<=0:raise ValueError('positive deadlines required')
        self.tx=tx;self.first=first_timeout;self.inter=inter_timeout
        self.time=-1;self.epoch=0;self.previous_fence=None
        self.end('not connected')
    def end(self,why):
        self.why=why;self.state='FENCED';self.deadline=None;self.fence=None
        self.values={};self.dtc_cursor=False;self.identity=None
    def tick(self,t):
        if t<self.time:raise ValueError('monotonic transport time')
        self.time=t
        if self.deadline is not None and t>=self.deadline:self.end(self.waiting+' timeout')
    def wait(self,first):
        self.waiting='first-byte' if first else 'inter-byte'
        self.deadline=self.time+(self.first if first else self.inter)
    def begin_observed_wake(self,t,fence,*,idle_confirmed=False,independent_raw_cd=None):
        # Call only after independently isolating old deliveries and launching
        # a new physical wake externally. This object does not drive wake.
        self.tick(t)
        why=wake_policy(idle_confirmed=idle_confirmed,independent_raw_cd=independent_raw_cd)
        if why!='START_AT_IDLE':raise ValueError(why)
        if self.state!='FENCED' or fence is None or fence is self.previous_fence:
            raise ValueError('new isolated receive fence required')
        self.fence=self.previous_fence=fence;self.epoch+=1;self.keypos=0
        self.state='KEY';self.buf=[];self.seq=2;self.completed=0;self.wait(True);self.why=None
    def send(self,b):
        try: self.tx(b)
        except Exception:
            self.end('transport send failed')
            raise
    def _issue(self,frame,key=None,expect=None):
        self.request=frame;self.active_key=key;self.query=expect;self.pos=0;self.buf=[]
        self.state='REQUEST';self.wait(True);self.send(frame[0]);return True
    def request_read(self,t,key):
        self.tick(t)
        if key not in self.queries:raise ValueError('not an approved read query')
        if self.state!='READY' or self.completed>=127:return False
        if key=='dtc_next' and not self.dtc_cursor:return False
        q=self.queries[key]
        if q.command in (1,3):f=(6,self.seq,q.command,q.size,q.addr>>8,q.addr&255,3)
        elif q.command==8:f=(4,self.seq,8,q.addr,3)
        else: f=(3,self.seq,q.command,3)
        # Non-DTC traffic is not allowed to silently preserve cursor authority.
        if key not in ('dtc_first','dtc_next'):self.dtc_cursor=False
        return self._issue(f,key,q)
    def request_close(self,t):
        self.tick(t)
        if self.state!='READY':return False
        # 00 reserved as the possible 128th request, not reused for data.
        return self._issue((3,self.seq&255,6,3))
    def receive(self,t,b,fence):
        self.tick(t)
        if self.state=='FENCED':return
        if fence is not self.fence:
            self.end('transport fence mismatch');return
        if type(b) is not int or not 0<=b<=255:
            self.end('framing error');return
        if self.state=='KEY':
            if b!=(0x55,0,0x81)[self.keypos]:self.end('wake keyword mismatch');return
            self.keypos+=1
            if self.keypos==3:
                self.state='IDENT';self.wait(True);self.send(0x7e)
            else:self.wait(False)
            return
        if self.state=='REQUEST':
            if b!=(self.request[self.pos]^255):self.end('request complement mismatch');return
            self.pos+=1;final=self.pos==len(self.request)-1
            if final and self.active_key is None:
                self.send(self.request[self.pos]);self.end('close sent; peer termination not independently confirmed')
                return
            if final:self.state='ANSWER'
            self.wait(final);self.send(self.request[self.pos]);return
        if self.state not in ('IDENT','ANSWER'):
            self.end('unsolicited RX');return
        if not self.buf:
            if self.state=='IDENT': valid=3<=b<=31
            elif self.active_key=='dtc_next':valid=b in (3,8)
            else:valid=b==self.query.size+3
            if not valid:self.end('frame length');return
        self.buf.append(b)
        if len(self.buf)<=self.buf[0]:
            self.wait(False);self.send(b^255);return
        if b!=3:self.end('frame terminator');return
        typ=self.buf[2]; seq=self.buf[1]; p=bytes(self.buf[3:-1])
        if self.state=='IDENT':
            if typ!=0xf6 or seq!=1 or p not in IDENTITIES:
                self.end('unsupported identity');return
            self.identity=p
        else:
            if seq!=self.seq+1:self.end('reply sequence');return
            if self.active_key=='dtc_next':
                if (typ,len(p)) not in ((0xfc,5),(0x09,0)):
                    self.end('DTC continuation reply type');return
            elif typ!=self.query.reply:
                self.end('reply type');return
            try: vals=self.decode(self.active_key,p)
            except ValueError as e:self.end(str(e));return
            self.values[self.active_key]=Observation(self.epoch,t,p,MappingProxyType(vals))
            if self.active_key in ('dtc_first','dtc_next'):self.dtc_cursor=typ==0xfc
            self.seq+=2;self.completed+=1
        self.buf=[];self.deadline=None;self.state='READY'
    def observation(self,t,key,*,max_age):
        if max_age<0:raise ValueError('nonnegative max age')
        self.tick(t); o=self.values.get(key)
        if o is None:return ('UNKNOWN',None)
        if t-o.received>max_age:return ('STALE',o)
        return ('FRESH',o)
