"""Read-only p951 24-byte decoder; no transport write API. Explicit framing, no 26-byte auto detection."""
class Decoder:
    def __init__(self):
        self.buf=bytearray(); self.rejected=0; self.failed=False
    def feed(self, data):
        if self.failed: return []
        out=[]
        for b in data:
            self.buf.append(b)
            if len(self.buf)==24:
                f=bytes(self.buf); self.buf.clear()
                if f[:2]!=b'\xaa\x55' or sum(f[2:23])&255 != f[23]:
                    self.failed=True; self.rejected+=1; return out
                out.append(f[2:23])
        return out
    def disconnect(self):
        self.buf.clear(); self.failed=True
    def reconnect(self):
        # Caller must establish known frame boundary; not auto-resync.
        self.buf.clear(); self.failed=False
