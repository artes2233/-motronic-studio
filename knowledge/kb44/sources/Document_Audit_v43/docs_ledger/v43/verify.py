from pathlib import Path
import csv,json,re
p=Path(__file__).resolve().parent;root=p.parent.parent
mask=(root/'temp_audit/mask.bin').read_bytes()
at=lambda a,n:mask[a-0x2000:a-0x2000+n]
assert at(0x26ad,3)==bytes.fromhex('ef f9 fb')
assert at(0x22a9,2)==bytes.fromhex('28 5f')
assert at(0x22fd,2)==bytes.fromhex('17 e1')
assert at(0x291a,2)==bytes.fromhex('17 e1')
roms={'b20':'stock25/b20/7951.bin','b25':'stock25/b25/7951.bin','cfaf':'temp_audit/7951.bin'}
out={}
for name,rom in roms.items():
 b=(root/rom).read_bytes();assert b[0x70]==6 and b[0x94:0x9a]==bytes.fromhex('00801b13801b')
 with (p/(name+'.csv')).open() as f: rows=list(csv.DictReader(f))
 assert len(rows)==48
 for r in rows:
  mode,old,ob,nb,nc,new,old4,new4=map(int,list(r.values())[:8]); assert nc==27 and ob==((old*257)^0x5a23)
  assert nb==(32787 if mode==1 else 32768)
  assert new==(old&0xbd if mode==1 else old&0xfe|0x40)
  assert r['overlay']==('1e8080800000000000000000' if mode!=1 else ''.join(f'{(old+31*a)&255:02x}' for a in range(0x4303,0x430f)))
  addr=set(int(v,16) for v in r['ext_changes'].split())
  allowed={0x4672,0x4673,0x46b4,0x46b7,0x46b8} if mode==1 else set(range(0x4303,0x430f))|set(range(0x4508,0x4518))|{0x46b8}
  assert addr<=allowed and len(addr)>=len(allowed)-2
  assert new4==(old4 if mode==1 else 128)
 cm,ins=map(int,re.search(r'cases=(\d+) instructions=(\d+)',(p/(name+'.log')).read_text()).groups())
 assert cm==1536
 out[name]=dict(cases=cm,instructions=ins,trace_rows=len(rows),isolated_close_cases=512)
(p/'report.json').write_text(json.dumps(dict(roms=out,totals={k:sum(v[k] for v in out.values()) for k in out['b20']}),indent=2)+'\n')
print(out)
