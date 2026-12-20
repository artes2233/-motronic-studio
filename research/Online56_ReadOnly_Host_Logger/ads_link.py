"""Read-only raw-byte ADS/K/L link controller. No hardware driver instantiated."""
from dataclasses import dataclass
from statistics import median
from typing import Protocol
from dme31 import DME31,wake_policy

P15_L='X6002.15/L/RXD-to-ECU'
P20_K='X6002.20/K/TXD-data'

@dataclass(frozen=True)
class BoardContract:
    separate_l_k: bool
    high_impedance_abort: bool
    clean_generation_tags: bool
    automatic_kw71_ack: bool
    echo_free: bool

@dataclass(frozen=True)
class IdleWitness:
    at: int
    source: str
    confirmed_idle: bool
    raw_cd: int|None=None

@dataclass(frozen=True)
class Event:
    generation: str
    at: int
    kind: str
    value: int|tuple[int,...]|None=None

class Backend(Protocol):
    # Board must physically isolate old RX; tags must be attached at capture.
    contract: BoardContract
    def now(self)->int: ...
    def isolate(self)->str: ...
    # Arm capture before the first wake pulse. Return wake completion timestamp.
    def wake(self,generation:str,route:str,symbols:tuple[int,...],symbol_ms:int,latest_start:int)->int: ...
    def uart(self,generation:str,rate:int,bits:int,parity:str,stop:int)->None: ...
    # Exactly one protected data byte; must enforce earliest/latest and return TX ticket.
    def enqueue(self,generation:str,route:str,byte:int,earliest:int,latest:int)->int: ...
    # Disable scheduled TX and leave both physical drivers high impedance.
    def release(self,generation:str)->None: ...

class AdsLink:
    def __init__(self,board:Backend,*,wake_route:str,known_rates:tuple[int,...],
                 ticks_per_second:int,witness_ttl:int,first_timeout:int,inter_timeout:int,
                 sync_timeout:int,ack_delay:int,key_ack_delay:int,block_gap:int,
                 max_rate_error=0.035, core_class=DME31):
        c=board.contract
        if not (c.separate_l_k and c.high_impedance_abort and c.clean_generation_tags and c.echo_free) or c.automatic_kw71_ack:
            raise ValueError('requires raw, isolated, echo-free ADS backend without auto ACK')
        if wake_route not in (P15_L,P20_K):raise ValueError('one separately validated wake route required')
        if not known_rates or any(type(v) is not int or v<=0 for v in known_rates) or len(set(known_rates))!=len(known_rates):
            raise ValueError('explicit approved UART rate candidates required')
        if min(ticks_per_second,witness_ttl,first_timeout,inter_timeout,sync_timeout)<=0 or not 0<max_rate_error<0.2:
            raise ValueError('positive clock and deadlines required')
        if min(ack_delay,key_ack_delay,block_gap)<0 or max(ack_delay,key_ack_delay)>=min(first_timeout,inter_timeout):
            raise ValueError('invalid pacing')
        self.b=board;self.route=wake_route;self.rates=known_rates;self.clock=ticks_per_second
        self.ttl=witness_ttl;self.first=first_timeout;self.inter=inter_timeout;self.sync_timeout=sync_timeout
        self.ack_delay=ack_delay;self.key_delay=key_ack_delay;self.block_gap=block_gap;self.rate_error=max_rate_error
        self.core=core_class(self._tx,first_timeout=first_timeout,inter_timeout=inter_timeout,profile='bosch_405_verified_family')
        self.state='FENCED';self.seen=set();self.generation=None;self.at=-1;self.reason='not attached'
        self.ticket=None;self.deadline=None;self.turn='block';self.not_before=0
    def _time(self,t):
        if t<self.at: self.abort('non-monotonic transport time');raise ValueError('non-monotonic transport time')
        self.at=t
    def abort(self,reason):
        g=self.generation;self.generation=None;self.state='FENCED';self.deadline=None
        self.reason=reason;self.core.end(reason)
        if g is not None:
            try:self.b.release(g)
            except Exception:self.reason=reason+'; backend failed to confirm local high impedance';raise
    def _what_idle(self,w,now):
        if w.source not in ('manual-operator','independent-speed'):
            raise ValueError('current independent/manual idle evidence only')
        if not 0<=now-w.at<=self.ttl:
            raise ValueError('idle evidence stale or future')
        if w.source=='independent-speed' and w.raw_cd is None:
            raise ValueError('independent raw speed required')
        policy=wake_policy(idle_confirmed=w.confirmed_idle,independent_raw_cd=w.raw_cd)
        if policy!='START_AT_IDLE':raise ValueError(policy)
    def start(self,w:IdleWitness):
        if self.state!='FENCED':raise ValueError('disconnect existing epoch first')
        t=self.b.now();self._what_idle(w,t);self._time(t)
        g=self.b.isolate()
        if type(g) is not str or not g or g in self.seen:
            self.b.release(g);raise ValueError('backend generation reused or invalid')
        self.seen.add(g);self.generation=g;self.ticket=None
        try:
            # Isolation/config can consume time. Recheck BEFORE emission, not after.
            self._what_idle(w,self.b.now())
            # Concept2: one start, address 0x10 LSB-first, one stop, nominal 200 ms.
            symbols=(0,)+tuple((0x10>>i)&1 for i in range(8))+(1,)
            done=self.b.wake(g,self.route,symbols,200,w.at+self.ttl)
            self._time(done);self.state='SYNC';self.reason=None
            self.deadline=done+self.sync_timeout
            self.fence=object()
            self.core.begin_observed_wake(done,self.fence,idle_confirmed=True)
            # The first profile receive deadline starts at wake completion, not preflight.
            self.core.deadline=self.deadline
        except Exception:
            self.abort('wake preparation or emission failed');raise
    def _select_rate(self,edges):
        if len(edges)!=10 or not all(type(x) is int for x in edges):
            raise ValueError('need 10 alternating 55 UART edge timestamps')
        d=[b-a for a,b in zip(edges,edges[1:])]
        d0=median(d)
        if d0<=0 or any(abs(x-d0)>0.15*d0 for x in d):
            raise ValueError('sync edges not a stable 55 bit period')
        rate=self.clock/d0
        hits=[v for v in self.rates if abs(v-rate)/v<=self.rate_error]
        if len(hits)!=1:raise ValueError('unsupported or ambiguous measured baud')
        return hits[0]
    def _tx(self,b):
        gap={'block':0,'normal':self.ack_delay,'keyword':self.key_delay}[self.turn]
        start=self.at+gap;latest=self.at+self.inter
        if self.generation is None or start>latest:raise ValueError('invalid TX lease/deadline')
        ticket=self.b.enqueue(self.generation,P20_K,b,start,latest)
        if type(ticket) is not int or ticket<0 or self.ticket is not None and ticket<=self.ticket:
            raise ValueError('nonmonotonic TX ticket in one lease')
        self.ticket=ticket;self.tx_earliest=start
    def tick(self,t):
        self._time(t)
        if self.state=='FENCED':return
        if self.state=='DRAIN_CLOSE':
            if t>=self.deadline:self.abort('close TX did not drain before deadline')
            return
        if self.state=='SYNC':
            if t>=self.deadline:self.abort('missing 55 sync')
            return
        self.core.tick(t)
        if self.core.state=='FENCED':self.abort(self.core.why)
    def event(self,e:Event):
        self.tick(e.at)
        if self.state=='FENCED':return
        if e.generation!=self.generation:
            self.abort('stale acquisition generation');return
        if e.kind in ('loss','framing','overflow'):
            self.abort('backend '+e.kind);return
        if self.state=='DRAIN_CLOSE':
            if e.kind=='tx_done' and e.value==self.ticket:
                if e.at<self.tx_earliest:self.abort('backend reported premature TX completion')
                else:self.abort('local CMD06 TX drained; peer not confirmed')
            elif e.kind!='tx_done':self.abort('unexpected RX during TX drain')
            return
        try:
            if self.state=='SYNC':
                if e.kind!='sync55' or not isinstance(e.value,tuple):
                    self.abort('expected acquisition-level 55 sync measurement');return
                if e.value[-1]>e.at or e.value[0]<self.core.time:
                    self.abort('sync edge time outside current wake');return
                self.rate=self._select_rate(e.value)
                self.b.uart(self.generation,self.rate,8,'N',1)
                self.state='LINK';self.deadline=None
                self.core.receive(e.at,0x55,self.fence);return
            if e.kind=='tx_done':return
            if e.kind!='byte':
                self.abort('unexpected backend event');return
            self.turn='keyword' if self.core.state=='KEY' and self.core.keypos==2 else 'normal'
            was=self.core.state
            self.core.receive(e.at,e.value,self.fence)
            if self.core.state=='FENCED':
                if self.core.why.startswith('close sent'):
                    self.state='DRAIN_CLOSE';self.deadline=e.at+self.first
                else:self.abort(self.core.why)
            elif self.core.state=='READY' and was!='READY':
                self.not_before=e.at+self.block_gap
        except Exception:
            self.abort('backend/protocol error');raise
    def request(self,t,key):
        self.tick(t)
        if self.state!='LINK' or t<self.not_before:return False
        self.turn='block'
        try:return self.core.request_read(t,key)
        except ValueError:
            if self.core.state=='FENCED':self.abort(self.core.why)
            raise
        except Exception:
            self.abort('backend TX scheduling failed');raise
    def close(self,t):
        self.tick(t)
        if self.state!='LINK' or t<self.not_before:return False
        self.turn='block'
        try:return self.core.request_close(t)
        except Exception:
            self.abort('backend close scheduling failed');raise
