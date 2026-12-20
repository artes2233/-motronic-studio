import csv,hashlib,json
from pathlib import Path
p=Path(__file__).resolve().parent
source=(p/'7016d5c6.md').read_text()
assert '0x6590 → 0x6D90' in source and 'm50b30_6800.bin' in source
out={}
for m,path in [('b20','stock25/b20/7951.bin'),('b25','stock25/b25/7951.bin'),('cfaf','temp_audit/7951.bin')]:
 r=Path(path).read_bytes()
 assert r[0x607f:0x608e]==bytes.fromhex('71 9f c5 39 bc 06 8b 68 18 40 d1 03 91 40 c5')
 assert r[0x6a18:0x6a1a]==b'\x90\x65'
 assert r[0x69cd:0x69d0]==b'\xf3\xf0\xff' and r[0x7a00:0x7a5b]==bytes([255])*91
 with (p/(m+'.csv')).open() as f:
  rows=[list(map(int,row.values())) for row in csv.DictReader(f)]
 keys=set()
 for base,b,v,lim,c,steps in rows:
  assert (base,b,v) not in keys
  keys.add((base,b,v))
  assert lim=={0xea00:0x6590,0x5000:0x6d90}[base]
  assert c==(0xdf if b&2 or v>lim else 0x9f)
 assert len(keys)==40
 out[m]=dict(cases=len(rows),steps=sum(r[-1] for r in rows),stock_code=r[0x69cd:0x69d0].hex(),stock_payload=r[0x7a00:0x7a5b].hex())
 assert out[m]==out['b20']
(p/'report.json').write_text(json.dumps(out,indent=2)+'\n')
print('PASS',sum(v['cases'] for v in out.values()),sum(v['steps'] for v in out.values()))
