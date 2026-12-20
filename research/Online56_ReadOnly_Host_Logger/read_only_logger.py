"""Write a JSONL journal of vetted observations; never transmit to an ECU."""
from decimal import Decimal
from quality009e import Monitor009e

def encode_value(value):
    v=value.value
    form='integer'
    if isinstance(v, Decimal):v=str(v);form='exact_decimal_string'
    elif isinstance(v,bytes):
        if value.unit=='flags':v=v.decode('ascii');form='flags_text'
        else:v=v.hex();form='hex'
    return dict(value=v,encoding=form,unit=value.unit,provenance=value.provenance)

class Logger:
    """Consume observations from the supported exclusive read-only switch.

    The supplied sink receives one dictionary at a time; it owns file IO.
    Reception time is a transport timestamp, not sensor publication time.
    """
    def __init__(self,sink,*,clock_label):
        self.sink=sink;self.clock=clock_label
        self.lease=None;self.monitor=None;self.last_epoch=0
    def event(self,event,t,**kw):
        self.sink(dict(type=event,clock=self.clock,ticks=t,**kw))
    def start(self,switch,lease,t):
        if self.lease is not None:raise ValueError('session already open')
        monitor=Monitor009e(switch,lease)
        epoch=switch._link.core.epoch
        if epoch<=self.last_epoch:raise ValueError('epoch must advance')
        self.lease=lease;self.monitor=monitor;self.switch=switch;self.epoch=epoch;self.last_epoch=epoch
        self.logged=set()
        self.event('session_start',t,epoch=epoch)
    def sample(self,key,t,max_age):
        if self.lease is None:raise ValueError('no log session')
        from ownership import OwnershipError
        try:
            status,obs=self.switch.read(self.lease,t,key,max_age)
        except OwnershipError:
            self.end(t,'ownership_or_transport_lost')
            return None
        if status!='FRESH' or obs is None or obs.epoch!=self.epoch:
            if key=='flag_byte_009e':self.monitor.read(t,max_age=max_age)
            return None
        stamp=(key,obs.received)
        if stamp in self.logged:return None
        if len(self.logged)>=127:raise ValueError('host data cap exceeded')
        values={k:encode_value(v) for k,v in obs.values.items()}
        if key=='flag_byte_009e':
            view=self.monitor.read(t,max_age=max_age)
            if (view.state,view.received)!=('FRESH',obs.received):return None
            values['observed_xor']=dict(value=view.observed_changed_mask,encoding='integer_or_null',unit='mask',
                provenance='between distinct eligible host observations; not an edge count')
        result=dict(type='sample',clock=self.clock,ticks=obs.received,epoch=obs.epoch,key=key,
                    observation_age_ticks=t-obs.received,payload_hex=obs.payload.hex(),values=values)
        self.sink(result)
        self.logged.add(stamp)
        return result
    def end(self,t,reason,**evidence):
        if self.lease is None:return
        self.event('session_end',t,epoch=self.epoch,reason=reason,samples=len(self.logged),**evidence)
        self.lease=None;self.monitor=None;self.logged.clear()
