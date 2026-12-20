"""P01 offline integration of reviewed read-only profiles. No serial driver."""
from types import MappingProxyType
from decimal import Decimal
from normal_profile import NormalDME31, LIVE, NONLIVE
from dme31 import Query, Value
from ownership import Switch, Mode, FACTORY, ONLINE, OwnershipError

GROUPS={'rpm_load_group':Query(1,0xcd,6,0xfe),'rpm_load_group_fd':Query(3,0xcd,6,0xfd)}
EXTRA=frozenset(('ignition_ae','tps_adc2','ubatt_adc3','iat_selector7','ect_selector8',*GROUPS))
class CoordinatedCore(NormalDME31):
    queries=MappingProxyType({**LIVE,**GROUPS})
    def decode(self,key,payload):
        if key not in GROUPS:return super().decode(key,payload)
        if len(payload)!=6:raise ValueError('group length')
        cd,d2=payload[0],payload[5]
        return {'rCD':Value(cd,'count','00CD; sequential group'), 'D2':Value(d2,'count','00D2; sequential group'),
                'rpm_display':Value(cd*40,'1/min','DIOLUM authored; uncalibrated'),
                'load_display':Value(Decimal(d2)*Decimal('.05'),'ms','DIOLUM diagnostic load; not injector duration'),
                'quality':Value(b'NON_ATOMIC|AUTHORED_DISPLAY_UNCALIBRATED','flags','group not simultaneous')}
class CoordinatedSwitch(Switch):
    def allowed(self,mode):
        # Do not broaden legacy factory owner or expose unverified candidates.
        return FACTORY if mode is Mode.FACTORY_READ_ONLY else ONLINE|EXTRA

# Weighted cyclic poll schedule. Units of each observation age are transport ticks.
# DTC reading is an exclusive, bounded optional operation, not periodic auto-clear.
CYCLE=('rpm_load_group','hlm_adc0','rpm_load_group','ignition_ae','rpm_load_group','tps_adc2',
       'rpm_load_group','hlm_adc0','rpm_load_group','ubatt_adc3','rpm_load_group','iat_selector7',
       'rpm_load_group','hlm_adc0','rpm_load_group','ect_selector8')
class Poller:
    cycle=CYCLE
    def __init__(self,switch,lease,*,dtc_budget=16):
        if lease.mode is not Mode.ONLINE_READ_ONLY:raise OwnershipError('online lease required')
        if type(dtc_budget) is not int or not 2<=dtc_budget<=127:raise ValueError('bounded DTC pages')
        self.switch=switch;self.lease=lease;self.index=0;self.pending=None;self.start=None
        self.dtc_budget=dtc_budget;self.pages=None;self.dtc_result=None;self.dtc_completed=None;self.dtc_state='UNKNOWN';self.close_requested=False
    def _live(self):return self.switch.phase=='INTERNAL' and self.switch._lease is self.lease
    def _invalidate(self):
        self.pages=None;self.dtc_result=None;self.dtc_completed=None;self.dtc_state='UNKNOWN';self.pending=None
    def request_dtc(self):
        if not self._live() or self.pages is not None or self.close_requested:return False
        self.pages=[];self.dtc_result=None;self.dtc_completed=None;self.dtc_state='PARTIAL';return True
    def step(self,t):
        self.switch.tick(t)
        if not self._live():self._invalidate();return 'NO_OWNER'
        link=self.switch._link;core=link.core
        if self.pending is not None:
            if core.state!='READY':return 'WAIT'
            o=core.values.get(self.pending)
            if o is None or o.epoch!=core.epoch or o.received<self.start:
                self.switch.force_release(self.lease,'missing current observation');self._invalidate();return 'FAULT'
            key=self.pending;self.pending=None
            if key in ('dtc_first','dtc_next'):
                if not o.payload:
                    self.dtc_result=tuple(self.pages);self.dtc_completed=o.received;self.pages=None;self.dtc_state='COMPLETE'
                else:
                    self.pages.append(o)
                    # Reserve one response for the explicit terminator, not an inferred end.
                    if len(self.pages)>=self.dtc_budget or core.completed>=127:
                        self.pages=None;self.dtc_result=None;self.dtc_state='PARTIAL_LIMIT';self.close_requested=True
        if core.state!='READY':return 'WAIT'
        if self.close_requested or core.completed>=127:
            if self.pages is not None:
                self.pages=None;self.dtc_result=None;self.dtc_state='PARTIAL_LIMIT'
            return 'CLOSE' if self.switch.graceful(self.lease,t) else 'WAIT'
        if self.pages is not None:
            key='dtc_first' if not self.pages else 'dtc_next'
        else:key=self.cycle[self.index]
        if not self.switch.ask(self.lease,t,key):return 'WAIT'
        self.pending=key;self.start=t
        if key not in ('dtc_first','dtc_next'):self.index=(self.index+1)%len(self.cycle)
        return key
    def dtc(self,t,*,max_age):
        if max_age<0:raise ValueError('nonnegative max age')
        self.switch.tick(t)
        if not self._live():self._invalidate()
        if self.dtc_state=='COMPLETE' and any(t-r.received>max_age for r in self.dtc_result):
            return 'STALE',self.dtc_result
        return self.dtc_state,self.dtc_result
