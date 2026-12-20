import csv,pathlib,unittest
from ads_link import AdsLink,BoardContract,Event,IdleWitness,P15_L,P20_K

FIX=pathlib.Path(__file__).parent/'fixtures'
class Fake:
    def __init__(self):
        self.contract=BoardContract(True,True,True,False,True)
        self.t=0;self.serial=0;self.pending=[];self.all=[];self.wakes=[]
        self.releases=[];self.rates=[];self.forced=None;self.lend_delay=0;self.active=None;self.actual_wake_delay=0
    def now(self):return self.t
    def isolate(self):
        self.serial+=1;self.t+=self.lend_delay;self.active=self.forced or str(self.serial)
        return self.active
    def wake(self,g,route,bits,period,latest_start):
        assert self.active==g
        self.t+=self.actual_wake_delay
        if self.t>latest_start:raise ValueError('hardware deadline passed before wake')
        self.wakes.append((g,route,bits,period));self.t+=1;return self.t
    def uart(self,g,rate,bits,parity,stop):
        assert self.active==g
        self.rates.append((rate,bits,parity,stop))
    def enqueue(self,g,route,b,early,late):
        assert g==self.active and route==P20_K and early<=late
        if self.t>=late:raise ValueError('hardware TX deadline passed')
        row=(len(self.all)+1,b,early,late)
        self.all.append(row);self.pending.append(row)
        return row[0]
    def release(self,g):
        self.pending.clear();self.active=None;self.releases.append(g)
def make(board,**kw):
    q=dict(wake_route=P15_L,known_rates=(10000,),ticks_per_second=3200000,
           witness_ttl=3000,first_timeout=500000,inter_timeout=210000,
           sync_timeout=20000,ack_delay=3200,key_ack_delay=3200,block_gap=80000)
    q.update(kw)
    return AdsLink(board,**q)
def table(p,n):
    with (p/(n+'.csv')).open() as f:return list(csv.DictReader(f,delimiter=';'))
def classify(r):
    k=(int(r['command'],16),int(r['address'],16))
    return {(1,0xcd):'speed_display',(3,0xcd):'speed_display_fd_check',
            (1,0xd2):'load_display',(3,0xd2):'load_display_fd_check',
            (3,0x457c):'airflow_457c',(8,0):'hlm_adc0',(7,0):'dtc_first',(9,0):'dtc_next'}[k]
def replay(p,closing):
    board=Fake();link=make(board); wr=table(p,'wire')
    first=wr[0];t0=int(first['start']);dt=int(first['bit'])
    board.t=t0-2;link.start(IdleWitness(board.t,'manual-operator',True))
    assert int(first['decoded'])==0x55
    board.t=int(first['sample_stop'])
    link.event(Event(link.generation,board.t,'sync55',tuple(t0+i*dt for i in range(10))))
    assert board.rates==[(10000,8,'N',1)]
    reads=table(p,'snapshot_read')
    bound=None
    if closing:
        life=table(p,'lifecycle')
        bound=next(int(x['cycle']) for x in life if x['event']=='closed')
        reads=[x for x in reads if x['epoch']=='1']
    n=0
    for x in wr[1:]:
        t=int(x['sample_stop'])
        if bound is not None and t>=bound:break
        board.t=t;link.event(Event(link.generation,t,'byte',int(x['decoded'])))
        assert link.state!='FENCED',link.reason
        if link.state=='DRAIN_CLOSE':
            assert link.core.state=='FENCED'
            # Replay TX completion witness at the native close cycle, not peer evidence.
            board.t=bound; link.event(Event(link.generation,bound,'tx_done',link.ticket))
            assert link.reason=='local CMD06 TX drained; peer not confirmed'
            break
        if link.core.state!='READY':continue
        if n:
            preceding=reads[n-1]
            kind=classify(preceding)
            o=link.core.observation(t,kind,max_age=0)[1]
            assert o.payload==bytes(int(y,16) for y in preceding['data_hex'].split())
        if n==len(reads):
            if not closing:break
            assert not link.close(t)
            board.t=link.not_before
            assert link.close(board.t)
            continue
        key=classify(reads[n])
        assert not link.request(t,key)
        board.t=link.not_before
        assert link.request(board.t,key);n+=1
    assert n==len(reads)
    expected=[int(x['data'],16) for x in table(p,'client') if x['event']=='TX' and (bound is None or int(x['cycle'])<bound)]
    assert [b for _,b,_,_ in board.all]==expected
    if closing:assert not board.pending and link.state=='FENCED'
    return n,len(expected)
class Tests(unittest.TestCase):
    def test_replay_native(self):
        for k,count in [('prg',(30,390)),('speed',(32,440))]:
            a=b=0
            for f in (FIX/k).iterdir():
                t,r=replay(f,k=='speed');a+=t;b+=r
            self.assertEqual((a,b),count)
    def test_preflight_blocks_before_any_pulse(self):
        b=Fake();l=make(b,witness_ttl=50)
        for w in (IdleWitness(0,'profile-cache',True,0),IdleWitness(0,'independent-speed',True,50),
                  IdleWitness(-51,'manual-operator',True),IdleWitness(1,'manual-operator',True),
                  IdleWitness(0,'independent-speed',True),IdleWitness(0,'manual-operator',False)):
            with self.assertRaises(ValueError):l.start(w)
        self.assertEqual((b.serial,len(b.wakes)),(0,0))
        b.lend_delay=51
        with self.assertRaises(ValueError):l.start(IdleWitness(0,'manual-operator',True))
        self.assertFalse(b.wakes);self.assertEqual(l.state,'FENCED');self.assertEqual(b.releases,['1'])
    def test_backend_catches_expiry_and_late_tx(self):
        b=Fake(); l=make(b,witness_ttl=50);b.actual_wake_delay=51
        with self.assertRaises(ValueError):l.start(IdleWitness(0,'manual-operator',True))
        self.assertFalse(b.wakes);self.assertEqual(l.state,'FENCED')
        b=Fake();l=make(b);l.start(IdleWitness(0,'manual-operator',True));g=l.generation
        l.event(Event(g,3000,'sync55',tuple(100+i*320 for i in range(10))))
        l.event(Event(g,5000,'byte',0))
        b.t=220000  # host stalled after acquisition captured KEY2
        with self.assertRaises(ValueError):l.event(Event(g,8000,'byte',0x81))
        self.assertEqual(l.state,'FENCED');self.assertFalse(b.pending)
    def test_aba_and_captured_stale_rx(self):
        b=Fake();l=make(b)
        for token in ('A','B'):
            b.forced=token;l.start(IdleWitness(b.t,'manual-operator',True));l.abort('disconnected')
        b.forced='A'
        with self.assertRaises(ValueError):l.start(IdleWitness(b.t,'manual-operator',True))
        self.assertEqual(len(b.wakes),2)
        b.forced='C';l.start(IdleWitness(b.t,'manual-operator',True))
        l.event(Event('A',b.t,'byte',0x55))
        self.assertEqual(l.reason,'stale acquisition generation');self.assertFalse(b.pending)
    def test_sync_and_rate_fail_closed(self):
        for kind,vals in [('byte',0x55),('sync55',tuple(range(10))),('sync55',(4,)*10)]:
            b=Fake();l=make(b)
            l.start(IdleWitness(b.t,'manual-operator',True))
            try:l.event(Event(l.generation,4000,kind,vals))
            except ValueError:pass
            self.assertEqual(l.state,'FENCED')
            self.assertFalse(b.rates);self.assertFalse(b.pending)
        b=Fake();l=make(b);l.start(IdleWitness(b.t,'manual-operator',True))
        l.tick(l.deadline)
        self.assertEqual(l.reason,'missing 55 sync')
    def test_hardware_contract_rejects_auto_ack(self):
        for bad in (BoardContract(True,True,True,True,True),BoardContract(True,True,True,False,False),
                    BoardContract(False,True,True,False,True)):
            b=Fake();b.contract=bad
            with self.assertRaises(ValueError):make(b)
    def test_loss_kills_pending_tx(self):
        b=Fake();l=make(b)
        l.start(IdleWitness(0,'manual-operator',True))
        self.assertEqual(b.wakes[0][1:],(P15_L,(0,0,0,0,0,1,0,0,0,1),200))
        g=l.generation
        l.event(Event(g,3000,'sync55',tuple(100+i*320 for i in range(10))))
        l.event(Event(g,5000,'byte',0));l.event(Event(g,8000,'byte',0x81))
        self.assertEqual(b.pending[-1][1:],(0x7e,11200,218000))
        l.event(Event(g,8001,'loss'))
        self.assertFalse(b.pending);self.assertFalse(l.core.values);self.assertEqual(l.state,'FENCED')
        self.assertEqual(len(b.wakes),1)
    def test_close_release_requires_own_tx_ticket(self):
        b=Fake();l=make(b)
        l.start(IdleWitness(0,'manual-operator',True));g=l.generation
        l.event(Event(g,3000,'sync55',tuple(100+i*320 for i in range(10))))
        t=3000
        for val in [0,0x81,13,1,0xf6,*b'5040021620',3]:
            t+=8000;l.event(Event(g,t,'byte',val))
        t=l.not_before;self.assertTrue(l.close(t))
        for v in (0xfc,0xfd,0xf9):
            t+=8000;l.event(Event(g,t,'byte',v))
        self.assertEqual(l.state,'DRAIN_CLOSE')
        l.event(Event(g,t+1,'tx_done',l.ticket-1));self.assertEqual(l.state,'DRAIN_CLOSE')
        l.tick(l.deadline)
        self.assertEqual(l.reason,'close TX did not drain before deadline')
        self.assertFalse(b.pending)
if __name__=='__main__':unittest.main(verbosity=2)
