"""Read-only Motronic host FSM; byte transport abstract, deadlines explicit."""
from dataclasses import dataclass

@dataclass(frozen=True)
class Read:
    cmd: int
    arg: int = 0
    size: int = 0
    def frame(self, seq):
        if self.cmd == 3 and 1 <= self.size <= 24 and 0x4000 <= self.arg <= 0x6000-self.size:
            return [6,seq,3,self.size,self.arg>>8,self.arg&255,3],0xfd,self.size
        if self.cmd == 8 and 0 <= self.arg <= 7:
            return [4,seq,8,self.arg,3],0xfb,2
        if self.cmd == 7 and self.arg==0:
            return [3,seq,7,3],0xfc,None
        raise ValueError("unsupported read")

class Poller:
    def __init__(self, tx, first, between):
        if min(first,between)<=0: raise ValueError("positive timeout required")
        self.tx,self.first,self.between=tx,first,between
        self.state='fenced'; self.t=-1; self.epoch=0; self.samples={}; self.fence=None; self.last_fence=None
    def fail(self, why):
        self.state='fenced';self.why=why;self.deadline=None;self.fence=None
        self.samples.clear()
    def reset(self):
        self.fail('reset')
    def start(self,t,transport_fence):
        # Fence is asserted by the transport only after old delivery is impossible
        # and a new physical wake was launched. It isn't a sequence/epoch counter.
        if self.state!='fenced' or transport_fence is None or transport_fence is self.last_fence or t<self.t:
            raise ValueError("fresh isolation+wake proof required")
        self.t=t;self.fence=self.last_fence=transport_fence;self.epoch+=1
        self.state='keys';self.deadline=t+self.first;self.key=0
        self.buf=[];self.seq=2;self.samples.clear();self.why=None
    def tick(self,t):
        if t<self.t: raise ValueError("monotonic time")
        self.t=t
        if self.state!='fenced' and self.deadline is not None and t>=self.deadline:
            self.fail(self.wait+' timeout' if self.state!='keys' else 'wake timeout')
    def wait_for(self,kind):
        self.wait=kind; self.deadline=self.t+(self.first if kind=='first-byte' else self.between)
    def start_read(self,t,q):
        self.tick(t)
        if self.state!='ready': return False
        if self.seq>254: self.fail('sequence exhausted');return False
        self.req,self.rtype,self.rsize=q.frame(self.seq);self.q=q;self.i=0;self.buf=[]
        self.state='request';self.wait_for('first-byte');self.tx(self.req[0]);return True
    def byte(self,t,b,transport_fence):
        self.tick(t)
        if self.state=='fenced': return
        if transport_fence is not self.fence: self.fail('transport fence mismatch');return
        if not isinstance(b,int) or not 0<=b<=255: self.fail('framing');return
        if self.state=='keys':
            if b != [0x55,0,0x81][self.key]: self.fail('keyword');return
            self.key+=1
            if self.key==3:
                self.state='id';self.wait_for('first-byte');self.tx(0x7e)
            else: self.wait_for('inter-byte')
            return
        if self.state=='request':
            if b!=(self.req[self.i]^255): self.fail('request complement');return
            self.i+=1
            if self.i==len(self.req)-1:
                self.state='answer';self.wait_for('first-byte')
            else: self.wait_for('inter-byte')
            self.tx(self.req[self.i]);return
        if self.state not in ('id','answer'): self.fail('unsolicited');return
        if not self.buf and (not 3<=b<=31 or self.state=='answer' and self.rsize is not None and b!=self.rsize+3):
            self.fail('block length');return
        self.buf.append(b);n=self.buf[0]
        if len(self.buf)<=n:
            self.wait_for('inter-byte');self.tx(b^255);return
        if b!=3: self.fail('terminator');return
        if self.state=='id':
            if self.buf[2]!=0xf6: self.fail('identity type');return
            self.identity=bytes(self.buf[3:-1])
        else:
            if self.q.cmd==7 and len(self.buf)-4 not in (0,5): self.fail('DTC first-page length');return
            if self.buf[2]!=self.rtype or self.buf[1]!=self.seq+1: self.fail('response command/sequence');return
            p=bytes(self.buf[3:-1])
            if self.q.cmd==3:
                for i,v in enumerate(p): self.samples[(3,self.q.arg+i)]=(v,t)
            elif self.q.cmd==8: self.samples[(8,self.q.arg)]=(int.from_bytes(p,'big'),t)
            else: self.samples[(7,0)]=(p,t) # raw first page, not complete DTC store
            self.seq+=2
        self.buf=[];self.deadline=None;self.state='ready'
    def sample(self,t,key,max_age):
        self.tick(t)
        if key not in self.samples:return None
        val,when=self.samples[key]
        age=t-when
        return self.epoch,val,age,age<=max_age

# Native VM byte replay. No serial port, no baud inference.
import csv, pathlib, unittest
ROOT=pathlib.Path('.')
def csvs(path,name):
    with (ROOT/path/(name+'.csv')).open() as f:
        yield from csv.DictReader(f,delimiter=';')
def native(path, want, mutate=None):
    expected=[]
    for r in csvs(path,'snapshot_read'):
        p=bytes(int(b,16) for b in r['data_hex'].split())
        if want==3:
            a=int(r['address'],16); q=Read(3,a,len(p))
        else:
            c=int(r['command'],16)
            if c!=want: break
            q=Read(want,int(r['param'],16) if want==8 else 0)
            if want==8 and q.arg>7:break
        expected.append((q,p,int(r['response_cycle'])))
        if want==3 and a<=0x457c<a+len(p) or want==7: break
    until=expected[-1][2]
    outs=[]; f=object(); runner=Poller(outs.append,500_000,210_000)
    rx=[(int(r['sample_stop']),int(r['decoded'])) for r in csvs(path,'wire')
        if int(r['sample_stop'])<=until+100 and r['wire_result']=='OK']
    tx=[int(r['data'],16) for r in csvs(path,'client') if r['event']=='TX' and int(r['cycle'])<=until]
    runner.start(rx[0][0]-1,f)
    for i,(at,v) in enumerate(rx):
        if mutate: at,v=mutate(i,at,v)
        runner.byte(at,v,f)
        if runner.state=='fenced': return runner
        if runner.state=='ready':
            nxt=runner.seq//2-1
            if nxt<len(expected): runner.start_read(at,expected[nxt][0])
            else:break
    assert outs==tx,(len(outs),len(tx),next(((i,a,b) for i,(a,b) in enumerate(zip(outs,tx)) if a!=b),None))
    for q,p,_ in expected:
        if want==3:
            for k,v in enumerate(p): assert runner.samples[(3,q.arg+k)][0]==v
        elif want==8:
            assert runner.samples[(8,q.arg)][0]==int.from_bytes(p,'big')
        else: assert runner.samples[(7,0)][0]==p
    return runner

class Tests(unittest.TestCase):
    def test_actual(self):
        for variant in ('b20','b25','cfaf'):
            with self.subTest(variant=variant):
                a=native('agent_online37/final/'+variant,3)
                self.assertIsNotNone(a.sample(a.t,(3,0x457c),0))
                self.assertFalse(a.sample(a.t+1,(3,0x457c),0)[-1])
                b=native('coord46/r0_'+variant,8)
                self.assertEqual(len(b.samples),8)
                c=native('coord51/final/'+variant,7)
                self.assertEqual(len(c.samples[(7,0)][0]),5)
                if variant=='b25': print('b25: RAW 457C=',a.samples[(3,0x457c)][0],
                                       'ADC7=',b.samples[(8,7)][0],'DTC first=',c.samples[(7,0)][0].hex())
    def setup_client(self):
        out=[]; q=Poller(out.append,50,20); f=object()
        q.start(0,f)
        for t,b in enumerate([0x55,0,0x81,4,1,0xf6,0x39,3],1):q.byte(t,b,f)
        self.assertEqual(q.state,'ready')
        p=Read(8,0);q.start_read(9,p)
        for t,item in enumerate(p.frame(2)[0][:-1],10):q.byte(t,item^255,f)
        self.assertEqual(q.state,'answer')
        return q,f
    def test_first(self):
        q,f=self.setup_client()
        q.tick(q.deadline)
        self.assertEqual(q.why,'first-byte timeout')
        q.byte(q.t+1,5,f)
        self.assertFalse(q.samples)
    def test_every_interbyte(self):
        for stop in range(1,6):
            q,f=self.setup_client()
            ans=[5,3,0xfb,0,111,3]
            for b in ans[:stop]:q.byte(q.t+1,b,f)
            q.tick(q.deadline)
            self.assertEqual(q.why,'inter-byte timeout')
            self.assertFalse(q.samples)
    def test_every_request_ack_and_handshake_timeout(self):
        for cut in range(4):
            q=Poller(lambda _:None,50,20); f=object(); q.start(0,f)
            for t,b in enumerate([0x55,0,0x81,4,1,0xf6,0x39,3],1): q.byte(t,b,f)
            p=Read(8,0);q.start_read(9,p)
            for t,b in enumerate(p.frame(2)[0][:cut],10): q.byte(t,b^255,f)
            q.tick(q.deadline)
            self.assertEqual(q.why,('inter-byte' if cut else 'first-byte')+' timeout')
        for cut in range(8):
            q=Poller(lambda _:None,50,20); f=object(); q.start(0,f)
            for t,b in enumerate([0x55,0,0x81,4,1,0xf6,0x39,3][:cut],1):q.byte(t,b,f)
            q.tick(q.deadline);self.assertEqual(q.state,'fenced')
    def test_stale(self):
        q,f=self.setup_client(); t=q.t
        saved=[5,3,0xfb,0,111,3]
        for b in saved:q.byte(q.t+1,b,f)
        self.assertTrue(q.samples)
        old=q.epoch;q.reset();self.assertFalse(q.samples)
        with self.assertRaises(ValueError): q.start(q.t+1,None)
        q.byte(q.t+1,0x55,f);self.assertEqual(q.state,'fenced')
        newer=object();q.start(q.t+1,newer)
        handshake=[0x55,0,0x81,4,1,0xf6,0x39,3]
        for b in handshake:q.byte(q.t+1,b,newer)
        p=Read(8,0);q.start_read(q.t+1,p)
        for b in p.frame(2)[0][:-1]:q.byte(q.t+1,b^255,newer)
        # Same valid response type, seq and bytes from old generation.
        for b in saved:q.byte(q.t+1,b,f)
        self.assertEqual((q.why,q.epoch),('transport fence mismatch',old+1))
        self.assertFalse(q.samples)
    def test_bad_frame(self):
        for at,bad,msg in ((0,31,'block length'),(1,5,'response command/sequence'),(2,0xfc,'response command/sequence'),(5,0,'terminator')):
            q,f=self.setup_client()
            ans=[5,3,0xfb,0,111,3];ans[at]=bad
            for b in ans:q.byte(q.t+1,b,f)
            self.assertEqual(q.why,msg)
            self.assertFalse(q.samples)
    def test_local_epoch_is_not_a_fence(self):
        q,f=self.setup_client();q.reset()
        # If a faulty transport re-labels old bytes as new, no on-wire field can detect this.
        new=object();q.start(q.t+1,new)
        for b in [0x55,0,0x81,4,1,0xf6,0x39,3]:q.byte(q.t+1,b,new)
        p=Read(8,0);q.start_read(q.t+1,p)
        for b in p.frame(2)[0][:-1]:q.byte(q.t+1,b^255,new)
        for stale in [5,3,0xfb,0,111,3]:q.byte(q.t+1,stale,new)
        self.assertEqual(q.samples[(8,0)][0],111) # intentionally exposes impossibility

if __name__=='__main__':unittest.main(verbosity=2)
