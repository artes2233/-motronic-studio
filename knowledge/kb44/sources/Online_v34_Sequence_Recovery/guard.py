"""Offline host policy, not native ECU transport. Cycles are model time."""
from dataclasses import dataclass

@dataclass(frozen=True)
class Request:
    seq: int
    address: int
    length: int
    issued: int

class Host:
    def __init__(self, lifetime=None):
        if lifetime is not None and lifetime <= 0: raise ValueError('lifetime')
        self.lifetime=lifetime
        self.active=False; self.generation=0; self.pending=None
        self.cells={}; self.last={}; self.next_seq=2; self.clock=0
    def fail(self):
        self.active=False; self.pending=None; self.cells.clear()
    def connect(self, t, endpoint):
        # Model proof object supplied by endpoint, not arbitrary caller flag.
        self.fail()
        if t<self.clock or not endpoint.consume_isolation(t): return False
        self.generation+=1; self.last.clear(); self.next_seq=2; self.clock=t; self.active=True
        return True
    def tick(self,t):
        if not self.active: return False
        if t<self.clock or (self.pending and self.lifetime is not None and t>self.pending.issued+self.lifetime):
            self.fail(); return False
        self.clock=t; return True
    def issue(self,t,a,n):
        if not self.tick(t): return None
        if self.pending or not 1<=n<=24 or not 0x4000<=a<a+n<=0x6000 or (a<0x46b9 and a+n>0x4672):
            self.fail(); return None
        seq=(self.next_seq+1)&255
        if seq in self.last and (self.lifetime is None or t<=self.last[seq]+self.lifetime):
            self.fail(); return None
        self.last[seq]=t; self.pending=Request(seq,a,n,t); self.next_seq=(self.next_seq+2)&255
        return self.pending
    def response(self,t,frame):
        if not self.tick(t): return False
        p=self.pending
        if not p or len(frame)!=p.length+4 or frame[:3]!=bytes([p.length+3,p.seq,0xfd]) or frame[-1]!=3:
            self.fail(); return False
        for i,b in enumerate(frame[3:-1]):
            if self.cells.get(p.address+i,(0,False,0))[1] is False:
                self.cells[p.address+i]=(b,False,t) # response arrival, not sample timestamp
        self.pending=None; return True
    def write(self,t,a,v):
        if not self.tick(t): return False
        if not 0x4000<=a<0x6000 or not 0<=v<=255:
            self.fail(); return False
        self.cells[a]=(v,True,t); return True

class Endpoint:
    """Synthetic exclusive endpoint: after close, no new old-generation enqueues.
    Queue may contain late bytes; all are discarded before open. Real ECU/driver
    must prove equivalent isolation including remote transmitter, not just flush()."""
    def __init__(self):
        self.closed=True; self.q=[]; self.generation=0; self.drained=False; self.last=0
    def close(self,t):
        assert t>=self.last; self.last=t; self.closed=True; self.drained=False
    def enqueue(self,g,due,data):
        if self.closed or g!=self.generation: return False
        self.q.append((due,data)); return True
    def drain(self,t):
        if not self.closed or t<self.last: return False
        self.last=t; self.q.clear(); self.drained=True; return True
    def consume_isolation(self,t):
        if not self.closed or not self.drained or self.q or t<self.last:return False
        self.closed=False; self.drained=False; self.generation+=1; self.last=t; return True

def frame(p,data): return bytes([len(data)+3,p.seq,0xfd])+bytes(data)+b'\x03'
