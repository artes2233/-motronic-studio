"""p951 RAW decoder with two-frame acquisition. No transport or write methods.
A SUM8-valid frame is a candidate, never cryptographically verified.
Keep one-frame lookahead; discard pending bytes on explicit disconnect.
"""
N=24

def valid(f):
    return len(f)==N and f[:2]==b'\xaa\x55' and sum(f[2:23])&255==f[23]

class Decoder:
    def __init__(self):
        self.buf=bytearray(); self.locked=False; self.discarded=0; self.losses=0
    def feed(self,data):
        self.buf.extend(data); out=[]
        while len(self.buf)>=2*N:
            if valid(self.buf[:N]) and valid(self.buf[N:2*N]):
                self.locked=True; out.append(bytes(self.buf[:N])); del self.buf[:N]
            else:
                if self.locked: self.losses+=1
                self.locked=False; self.discarded+=1; del self.buf[0]
        return out
    def disconnect(self):
        self.discarded+=len(self.buf);self.buf.clear();self.locked=False
