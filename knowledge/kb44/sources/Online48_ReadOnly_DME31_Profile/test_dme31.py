import csv,os,pathlib,unittest
from dme31 import DME31,wake_policy

ROOT=pathlib.Path(os.getenv('DME31_FIXTURES',pathlib.Path(__file__).parent/'fixtures'))
FAMILY='bosch_405_verified_family'
def parser(tx,first=500000,inter=210000):return DME31(tx,first_timeout=first,inter_timeout=inter,profile=FAMILY)
def rows(p,n):
    with (p/(n+'.csv')).open() as f:return list(csv.DictReader(f,delimiter=';'))
def classify(r):
    k=(int(r['command'],16),int(r['address'],16))
    return {(1,0xcd):'speed_display',(3,0xcd):'speed_display_fd_check',(1,0xd2):'load_display',(3,0xd2):'load_display_fd_check',
            (3,0x457c):'airflow_457c',(8,0):'hlm_adc0',(7,0):'dtc_first',(9,0):'dtc_next'}[k]
def witness(path,close=None,exact=None):
    rr=rows(path,'snapshot_read')
    if close:rr=[r for r in rr if r['epoch']=='1']
    out=[];v=parser(out.append);f=object();n=0
    w=rows(path,'wire')
    v.begin_observed_wake(int(w[0]['sample_stop'])-1,f,idle_confirmed=True)
    for wrow in w:
        t=int(wrow['sample_stop']);b=int(wrow['decoded'])
        if close and t>=close:break
        v.receive(t,b,f)
        if v.state=='FENCED':
            if close and v.why.startswith('close sent'):break
            raise AssertionError(v.why)
        if v.state!='READY':continue
        if n:
            last=rr[n-1]
            k=classify(last)
            status,o=v.observation(t,k,max_age=0)
            assert status=='FRESH' and o.payload==bytes(int(x,16) for x in last['data_hex'].split())
            assert v.observation(t,k,max_age=0)==('FRESH',o)
        if n==len(rr):
            if close:v.request_close(t);continue
            break
        assert v.request_read(t,classify(rr[n])); n+=1
    tx=[int(r['data'],16) for r in rows(path,'client') if r['event']=='TX' and (close is None or int(r['cycle'])<close)]
    assert out==tx and n==len(rr),(len(out),len(tx),n,len(rr))
    if exact is not None:assert n==exact
    if close:
        assert v.state=='FENCED' and v.why.startswith('close sent') and v.values=={}
    return v,n,len(out)
   
class ProfileTest(unittest.TestCase):
    def boot(self):
        self.out=[]; self.f=object(); self.v=parser(self.out.append,50,20)
        self.v.begin_observed_wake(0,self.f,idle_confirmed=True)
        for b in [0x55,0,0x81,13,1,0xf6,*b'5040021620',3]: self.byte(b)
        self.assertEqual(self.v.state,'READY')
    def byte(self,b,f=None):self.v.receive(self.v.time+1,b,self.f if f is None else f)
    def poll(self,key,data,reply,fc=None):
        assert self.v.request_read(self.v.time+1,key)
        request=tuple(self.v.request)
        for x in request[:-1]: self.byte(x^255)
        seq=request[1]+1
        for x in [len(data)+3,seq if fc is None else fc,reply,*data,3]:self.byte(x)
    def test_native_30_frames(self):
        for rom in ('b20','b25','cfaf'):
            v,n,tx=witness(ROOT/'prg'/rom,exact=10)
            self.assertEqual(v.values['hlm_adc0'].values['hlm_display'].value, __import__('decimal').Decimal('5.147025'))
            self.assertEqual(v.values['speed_display'].values['rpm_display'].value,1320)
            print(rom,'PRG',n,tx)
    def test_active_above_gate_on_native_all_sources(self):
        for rom in ('b20_high','b25_at','b25_high','cfaf_high'):
            p=ROOT/'speed'/rom
            close=next(int(a['cycle']) for a in rows(p,'lifecycle') if a['event']=='closed')
            speed=rows(p,'speed')
            high={int(a['cmd'],16) for a in speed if int(a['cd'],16)>=50 and a['generation']=='1' and a['pc'] in ('2d4e','2ad7','2b51')}
            self.assertEqual(high,{3,7,8,9})
            v,n,tx=witness(p,close=close,exact=8)
            print(rom,'speed witness',n,tx)
    def test_wake_policy_active_continues(self):
        self.assertEqual(wake_policy(idle_confirmed=True,independent_raw_cd=50),'DEFER_HIGH_SPEED')
        self.assertEqual(wake_policy(idle_confirmed=True,independent_raw_cd=49),'START_AT_IDLE')
        self.assertEqual(wake_policy(),'IDLE_CONFIRMATION_REQUIRED')
        self.boot()
        self.poll('speed_display',[51,0],0xfe)
        self.poll('hlm_adc0',[3,255],0xfb)
        self.assertEqual(self.v.observation(self.v.time,'hlm_adc0',max_age=0)[0],'FRESH')
        self.assertEqual(self.v.observation(self.v.time+1,'hlm_adc0',max_age=0)[0],'STALE')
    def test_no_writes_or_false_dtc_cursor(self):
        self.boot();n=len(self.out)
        for name in ('write','clear_dtc','actuator','arbitrary_address'):
            with self.assertRaises(ValueError):self.v.request_read(self.v.time+1,name)
        self.assertFalse(self.v.request_read(self.v.time+1,'dtc_next'))
        self.assertEqual(len(self.out),n)
        self.poll('dtc_first',[1,2,3,4,5],0xfc)
        self.poll('dtc_next',[],9)
        self.assertFalse(self.v.request_read(self.v.time+1,'dtc_next'))
    def test_framing_identity_sequence_invalidations(self):
        for data,typ,seq,why in [([4,0],0xfb,None,'ADC0 outside verified 10-bit payload'),
                                   ([0,1],0xfd,None,'reply type'),
                                   ([0,1],0xfb,3,'reply sequence')]:
            self.boot();self.poll('speed_display',[33,0],0xfe); self.poll('hlm_adc0',data,typ,seq)
            self.assertEqual(self.v.why,why)
            self.assertEqual(self.v.observation(self.v.time,'speed_display',max_age=100),('UNKNOWN',None))
        v=parser(lambda _:None,50,20)
        f=object();v.begin_observed_wake(0,f,idle_confirmed=True)
        for i,b in enumerate([0x55,0,0x81,4,1,0xf6,0x41,3],1):v.receive(i,b,f)
        self.assertEqual(v.why,'unsupported identity')
    def test_timeouts_and_reconnect_fence(self):
        self.boot();self.assertTrue(self.v.request_read(self.v.time+1,'hlm_adc0'))
        for b in self.v.request[:-1]:self.byte(b^255)
        self.v.tick(self.v.deadline)
        self.assertEqual(self.v.why,'first-byte timeout')
        with self.assertRaises(ValueError):self.v.begin_observed_wake(self.v.time+1,self.f,idle_confirmed=True)
        older=self.f;new=object()
        self.v.begin_observed_wake(self.v.time+1,new,idle_confirmed=True)
        self.byte(0x55,older)
        self.assertEqual(self.v.why,'transport fence mismatch')
        self.boot();self.assertTrue(self.v.request_read(self.v.time+1,'hlm_adc0'))
        for b in self.v.request[:-1]:self.byte(b^255)
        self.byte(5);self.v.tick(self.v.deadline)
        self.assertEqual(self.v.why,'inter-byte timeout')
    def test_reserve_close_before_reuse(self):
        self.boot()
        for _ in range(127):self.poll('speed_display',[33,0],0xfe)
        self.assertFalse(self.v.request_read(self.v.time+1,'speed_display'))
        self.assertTrue(self.v.request_close(self.v.time+1))
        self.assertEqual(self.v.request,(3,0,6,3))
        for b in (3,0,6):self.byte(b^255)
        self.assertEqual(self.v.state,'FENCED');self.assertFalse(self.v.values)
if __name__=='__main__':unittest.main(verbosity=2)
