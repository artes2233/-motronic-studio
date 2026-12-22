import unittest
from feedback import Feedback,Inputs,Calibration,Intent,Ticket,HZ,WINDOW
RUN='a'*32
OTHER='b'*32
CONTROL=Inputs(840000,(126,100,811,360,728,240),0,11,20)

def view(ticket):
    start,slot=ticket.start,ticket.slot
    end=(slot+1)*WINDOW
    p=ticket.inputs
    scope=dict(run=ticket.run,slot=slot,nativeStart=start,nativeEnd=end,nativeHz=HZ)
    levels=dict(initial=0,final=0,highTicks=(end-start)//4,camRise=1,camFall=1,directRise=0,directFall=0)
    return dict(run=ticket.run,source='B25_VM',done=False,nativeClockHz=HZ,timingProfile='B25_VM_COMPAT_12MHZ',
       frame=dict(slot=slot,nativeTick=end,rpm=p.rpm_milli/1000,pedal=p.pedal,load=p.load,air=p.intake),
       mapEvidence=dict(scope,schema='studio-v2-map-evidence/v1',kind='window',epoch=1,semantics='last-read-per-map-per-slot'),
       iacEvidence=dict(scope,schema='studio-v2-b25-iac/v1',source='STOCK_B25_VM_IOS0',hso2=levels,hso3=dict(levels,highTicks=(end-start)//2)),
       logicalIoEvidence=dict(scope,schema='studio-v2-b25-logical-io/v1',source='STOCK_B25_VM_IO',hso0=dict(rise=3,fall=1),
          fuel6040=dict(accepted=1,lastRaw=0,lastNativeTick=end)))

class TestFeedback(unittest.TestCase):
    def setup_coordinator(self,calibrator=lambda o:Intent(.4,.8,.5),**kw):
        return Feedback(RUN,pinned_worker=True,calibration=Calibration('TEST:synthetic-plant-map',calibrator),**kw)

    def first(self,c):
        t=c.begin(0,lambda _:CONTROL)
        self.assertEqual(t.inputs.wire(),'1 840000 126 100 811 360 728 240')
        return t,view(t)

    def test_causality_and_zero_raw(self):
        observed=[]
        def calibration(a):
            observed.append((a.ticket.slot,a.last_fuel_raw))
            return Intent(a.last_fuel_raw/65535,.8,a.hso2_high_ticks/a.span_ticks)
        def plant(i):return CONTROL if i is None else Inputs(842000,CONTROL.adc,0,11,20)
        c=self.setup_coordinator(calibration);t=c.begin(0,plant);self.assertEqual(t.inputs,CONTROL)
        self.assertEqual(observed,[]);c.accept(t,40,view(t))
        u=c.begin(40,plant);self.assertEqual((u.slot,u.start,u.inputs.rpm_milli),(1,WINDOW,842000))
        self.assertEqual(observed,[(0,0)])

    def test_no_calibration(self):
        c=Feedback(RUN,pinned_worker=True);t,v=self.first(c);c.accept(t,40,v)
        c.begin(40,lambda i:(self.assertIsNone(i),CONTROL)[1])

    def test_missing_pair_and_age(self):
        for absence in ('iacEvidence','logicalIoEvidence'):
            c=self.setup_coordinator();t,v=self.first(c);c.accept(t,40,v)
            u=c.begin(40,lambda i:(self.assertIsNotNone(i),CONTROL)[1]);z=view(u);z[absence]=None
            self.assertIsNone(c.accept(u,80,z))
            c.begin(80,lambda i:(self.assertIsNone(i),CONTROL)[1])
        for a,b in ((40,890),(849,850),(850,850)):
            c=self.setup_coordinator();t,v=self.first(c);c.accept(t,a,v)
            c.begin(b,lambda i:(self.assertIsNone(i),CONTROL)[1])

    def test_bad_origin_profile_or_applied_input(self):
        bad=[('run',None,OTHER),('source',None,'M50_MODEL'),('done',None,True),('timingProfile',None,'8MHz'),
             ('frame','rpm',839),('frame','pedal',False),('frame','nativeTick',WINDOW+200),('frame','slot',1),
             ('mapEvidence','kind','off'),('mapEvidence','epoch',True),('iacEvidence','run',OTHER),
             ('iacEvidence','nativeEnd',WINDOW+1),('logicalIoEvidence','slot',1),('logicalIoEvidence','source','SYNTHETIC')]
        for key,field,value in bad:
            with self.subTest(key=key,field=field):
                c=self.setup_coordinator();t,v=self.first(c)
                if field is None:v[key]=value
                else:v[key][field]=value
                with self.assertRaises(ValueError):c.accept(t,40,v)
                self.assertTrue(c.closed);self.assertIsNone(c.last)

    def test_foreign_ticket_unpinned_replay_cancel(self):
        c=self.setup_coordinator();t,v=self.first(c)
        with self.assertRaises(ValueError):c.accept(Ticket(**vars(t)),40,v)
        c=Feedback(RUN,pinned_worker=False);t,v=self.first(c)
        with self.assertRaises(ValueError):c.begin(1,lambda _:CONTROL)
        with self.assertRaises(ValueError):c.accept(t,40,v)
        c=self.setup_coordinator();t,v=self.first(c);c.accept(t,40,v)
        with self.assertRaises(ValueError):c.accept(t,41,v)
        c=self.setup_coordinator();t,v=self.first(c);c.close()
        with self.assertRaises(ValueError):c.accept(t,40,v)

    def test_fuel_timing_counts_or_no_event(self):
        for ack in (dict(accepted=1,lastRaw=0,lastNativeTick=-1),dict(accepted=0,lastRaw=0,lastNativeTick=None),
                    dict(accepted=1,lastRaw=65536,lastNativeTick=0)):
            c=self.setup_coordinator();t,v=self.first(c);v['logicalIoEvidence']['fuel6040']=ack
            with self.assertRaises(ValueError):c.accept(t,40,v)
        c=self.setup_coordinator();t,v=self.first(c)
        v['logicalIoEvidence']['fuel6040']=dict(accepted=0,lastRaw=None,lastNativeTick=None)
        v['logicalIoEvidence']['hso0']=dict(rise=0,fall=0)
        self.assertIsNone(c.accept(t,40,v).last_fuel_raw)
        with self.assertRaises(ValueError):c.begin(40,lambda _:CONTROL)

    def test_nonfinite_backward_and_reentrant(self):
        c=self.setup_coordinator(lambda _:Intent(idle=float('nan')));t,v=self.first(c);c.accept(t,40,v)
        with self.assertRaises(ValueError):c.begin(40,lambda _:CONTROL)
        c=self.setup_coordinator();t,v=self.first(c);c.accept(t,40,v)
        with self.assertRaises(ValueError):c.begin(39,lambda _:CONTROL)
        c=self.setup_coordinator()
        with self.assertRaises(ValueError):c.begin(0,lambda _:c.begin(0,lambda __:CONTROL))
        self.assertTrue(c.closed)
        c=self.setup_coordinator()
        with self.assertRaises(ValueError):c.begin(0,lambda _:(c.close(),CONTROL)[1])
        self.assertIsNone(c.pending)

    def test_immutable_snapshot_and_continuity(self):
        c=self.setup_coordinator();t,v=self.first(c);o=c.accept(t,40,v)
        v['iacEvidence']['hso2']['highTicks']=0
        self.assertEqual(o.hso2_high_ticks,WINDOW//4)
        u=c.begin(40,lambda _:CONTROL);v=view(u);v['iacEvidence']['hso2'].update(initial=1,final=1)
        with self.assertRaises(ValueError):c.accept(u,80,v)
