import csv,json
from pathlib import Path
p=Path(__file__).resolve().parent
out={}
for m,fn,lim in [('b20','stock25/b20/7951.bin',46296),('b25','stock25/b25/7951.bin',43478),('cfaf','temp_audit/7951.bin',43478)]:
 r=Path(fn).read_bytes()
 assert int.from_bytes(r[0x6a16:0x6a18],'little')==lim
 assert r[0x433e:0x435b]==bytes.fromhex('5d 32 49 1c 6f 01 72 44 1c 0c 01 1c 8f 68 16 1c af 01 5b 46 1e 64 1e 1c c3 01 cc 44 1c')
 lookup={};n=0
 with (p/(m+'.csv')).open() as f:
  for row in csv.DictReader(f):
   b,raw,add,d,q,rem,got,steps=map(int,row.values())
   assert (b,raw,add) not in lookup
   x=b*25*raw
   assert lim==d and (q,rem)==divmod(x,d) and got==q+add
   lookup[b,raw,add]=got;n+=steps
 assert len(lookup)==144
 out[m]={'vectors':len(lookup),'steps':n,'divisor':lim,'example44CC':lookup[80,4000,3]}
(p/'report.json').write_text(json.dumps(out,indent=2)+'\n')
print(out)
