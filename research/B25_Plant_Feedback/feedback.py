"""One-window-delayed plant feedback. Not a hardware driver.

Call only at a trusted host boundary. The caller verifies the worker and asset
pins and serialized full input application, and owns the S/H/OFF lifecycle.
The Studio payload is not an authentication credential.
"""
from dataclasses import dataclass
from math import isfinite
import re
from typing import Callable

HZ=12_000_000
WINDOW=HZ//25

def need(ok,why):
    if not ok:raise ValueError(why)
def integer(x,lo,hi):return type(x) is int and lo<=x<=hi
def number(x):return type(x) in (int,float) and isfinite(x)
def object_(x):
    need(isinstance(x,dict),'missing evidence object')
    return x

@dataclass(frozen=True)
class Inputs:
    rpm_milli:int
    adc:tuple  # ADC0, ADC2, ADC3, ADC6, MUX0, MUX1
    pedal:int
    load:int
    intake:int

    def wire(self):
        need(integer(self.rpm_milli,0,6800000) and type(self.adc) is tuple
             and len(self.adc)==6 and all(integer(x,0,1023) for x in self.adc)
             and integer(self.pedal,0,100) and integer(self.load,0,60)
             and integer(self.intake,0,50),'invalid local worker input')
        return '1 '+' '.join(map(str,(self.rpm_milli,*self.adc)))

@dataclass(frozen=True)
class Ticket:
    run:str
    slot:int
    start:int
    inputs:Inputs
    sent_ms:int

@dataclass(frozen=True)
class Observation:
    ticket:Ticket
    end:int
    accepted_ms:int
    hso2_high_ticks:int
    hso3_high_ticks:int
    hso0_timer_edges:int
    fuel_acks:int
    last_fuel_raw:int|None

    @property
    def span_ticks(self):return self.end-self.ticket.start

@dataclass(frozen=True)
class Intent:
    """Dimensionless simulated demands; never physical fuel ms, timing or PWM."""
    fuel:float|None=None
    ignition:float|None=None
    idle:float|None=None

@dataclass(frozen=True)
class Calibration:
    provenance:str
    convert:Callable[[Observation],Intent]

def _channel(j,span,previous):
    j=object_(j)
    a,b,high=[j.get(k) for k in ('initial','final','highTicks')]
    edges=[j.get(k) for k in ('camRise','camFall','directRise','directFall')]
    need(integer(a,0,1) and integer(b,0,1) and integer(high,0,span)
         and all(integer(x,0,65535) for x in edges)
         and edges[0]+edges[2]-edges[1]-edges[3]==b-a
         and (any(edges) or high==a*span)
         and (previous is None or a==previous),'invalid HSO levels or continuity')
    return high,b

class Feedback:
    """One local run; sequential request/accept, no I/O or default calibration."""
    def __init__(self,run,*,pinned_worker,calibration=None,max_age_ms=850):
        need(type(run) is str and re.fullmatch('[a-f0-9]{32}',run)
             and type(pinned_worker) is bool and integer(max_age_ms,1,850),'invalid session')
        need(calibration is None or (type(calibration) is Calibration
             and type(calibration.provenance) is str and calibration.provenance.strip()
             and callable(calibration.convert)),'invalid explicit calibration')
        self.run,self.pinned_worker,self.calibration=run,pinned_worker,calibration
        self.max_age_ms=max_age_ms
        self.slot=self.start=self.clock=0
        self.last=self.pending=self.levels=None
        self.closed=self._busy=False

    def _clock(self,ms):
        need(integer(ms,self.clock,2**53-1),'stale host clock')
        self.clock=ms

    def begin(self,ms,plant):
        """Invoke the local simulated plant with only the immediately prior intent."""
        need(not self.closed and not self._busy and self.pending is None,'closed or input already in flight')
        self._busy=True
        try:
            self._clock(ms)
            last,self.last=self.last,None
            intent=None
            if self.calibration and last and last.ticket.slot==self.slot-1 and last.end==self.start:
                if ms-last.accepted_ms<self.max_age_ms and ms-last.ticket.sent_ms<self.max_age_ms:
                    candidate=self.calibration.convert(last)
                    need(type(candidate) is Intent,'invalid simulated intent')
                    for x in (candidate.fuel,candidate.ignition,candidate.idle):
                        need(x is None or(number(x) and 0<=x<=1),'out-of-range simulated intent')
                    need((last.fuel_acks or candidate.fuel is None)
                         and(last.hso0_timer_edges or candidate.ignition is None),
                         'unobserved fuel or firing must remain unavailable')
                    intent=candidate
            control=plant(intent)
            need(not self.closed and type(control) is Inputs,'plant closed or did not produce an input')
            control.wire()
            self.pending=Ticket(self.run,self.slot,self.start,control,ms)
            return self.pending
        except Exception:
            self.close()
            raise
        finally:self._busy=False

    def accept(self,ticket,ms,view):
        """Accept the host's already-published S+J observation for this exact ticket."""
        need(not self.closed and not self._busy,'closed or reentrant session')
        try:
            self._clock(ms)
            need(ticket is self.pending and ticket is not None,'foreign/duplicate ticket')
            v=object_(view)
            need(v.get('run')==self.run and v.get('source')=='B25_VM'
                 and v.get('done') is False and v.get('nativeClockHz')==HZ
                 and v.get('timingProfile')=='B25_VM_COMPAT_12MHZ','wrong run or profile')
            frame,mark=object_(v.get('frame')),object_(v.get('mapEvidence'))
            end=frame.get('nativeTick')
            slot=self.slot
            need(integer(frame.get('slot'),slot,slot) and integer(end,(slot+1)*WINDOW,(slot+1)*WINDOW+199),'wrong S window')
            want=ticket.inputs
            need(number(frame.get('rpm')) and frame['rpm']==want.rpm_milli/1000
                 and all(integer(frame.get(k),a,a) for k,a in zip(('pedal','load','air'),(want.pedal,want.load,want.intake))),
                 'wrong applied input echo')
            def same(j):
                need(j.get('run')==self.run and integer(j.get('slot'),slot,slot)
                     and integer(j.get('nativeStart'),self.start,self.start)
                     and integer(j.get('nativeEnd'),end,end) and integer(j.get('nativeHz'),HZ,HZ),'foreign receipt window')
            same(mark)
            need(mark.get('schema')=='studio-v2-map-evidence/v1' and mark.get('kind')=='window'
                 and integer(mark.get('epoch'),1,1) and mark.get('semantics')=='last-read-per-map-per-slot',
                 'wrong window marker')
            a,b=v.get('iacEvidence'),v.get('logicalIoEvidence')
            self.last=None
            if a is not None and b is not None:
                need(self.pinned_worker,'worker/profile not approved')
                a,b=object_(a),object_(b)
                same(a);same(b)
                need(a.get('schema')=='studio-v2-b25-iac/v1' and a.get('source')=='STOCK_B25_VM_IOS0'
                     and b.get('schema')=='studio-v2-b25-logical-io/v1'
                     and b.get('source')=='STOCK_B25_VM_IO','wrong output source')
                levels=self.levels or(None,None)
                h2,l2=_channel(a.get('hso2'),end-self.start,levels[0])
                h3,l3=_channel(a.get('hso3'),end-self.start,levels[1])
                self.levels=(l2,l3)
                h=object_(b.get('hso0'))
                counts=[h.get(k) for k in ('rise','fall')]
                fuel=object_(b.get('fuel6040'))
                ack,raw,tick=[fuel.get(k) for k in ('accepted','lastRaw','lastNativeTick')]
                need(all(integer(x,0,65535) for x in counts+[ack])
                     and(integer(raw,0,65535) and integer(tick,self.start,end)
                         if ack else raw is None and tick is None),'invalid J2 counts or timing')
                self.last=Observation(ticket,end,ms,h2,h3,sum(counts),ack,raw)
            else:self.levels=None
            self.slot,self.start,self.pending=slot+1,end,None
            return self.last
        except Exception:
            self.close()
            raise

    def close(self):
        """Use on power-off, timeout, origin failure, cancellation or restart."""
        self.closed=True
        self.pending=self.last=self.levels=None
