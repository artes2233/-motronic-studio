from host import Decoder
from pathlib import Path
raw=Path('uart.bin').read_bytes(); frames=[raw[i:i+24] for i in range(0,len(raw),24)]
expected=[bytes((s+17*i)&255 for i in range(21)) for s in range(256)]
assert len(frames)==256
for chunk in range(1,98):
 d=Decoder(); got=[]
 for i in range(0,len(raw),chunk):got+=d.feed(raw[i:i+chunk])
 assert got==expected and not d.failed and not d.buf
print('97 chunk sizes, 24832 correctly decoded VM frames PASS')
n=0
for f in frames:
 for bit in range(192):
  bad=bytearray(f); bad[bit//8]^=1<<(bit%8); d=Decoder()
  assert d.feed(bad+f)==[] and d.failed; n+=1
print(f'{n} single-bit corruption cases fail closed PASS')
for i in range(24):
 d=Decoder(); assert d.feed(frames[0][:i])==[]; d.disconnect(); assert d.feed(frames[1])==[]; d.reconnect(); assert d.feed(frames[1])==[expected[1]]
print('24 disconnect/reconnect boundaries PASS (known frame boundary required)')
# SUM8 collision remains undetectable, documented counterexample.
f=bytearray(frames[0]); f[2]+=1; f[3]-=1; d=Decoder(); assert d.feed(f)!=[expected[0]] and not d.failed
print('KNOWN LIMIT: compensating two-byte corruption accepted by SUM8')
