from pathlib import Path
import csv,re,json
p=Path(__file__).resolve().parent;root=p.parent.parent
paths={'b20':'stock25/b20/7951.bin','b25':'stock25/b25/7951.bin','cfaf':'temp_audit/7951.bin'}
report={}
for n,path in paths.items():
 b=(root/path).read_bytes()
 assert b[0x12ae:0x12c3]==bytes.fromhex('b3013e461cb01c1e18011e7f0158fe1c741e1ddb4a')
 assert b[0x7e58]==128 and list(b[0x6bdd:0x6be2])==[235,132,37,206,139]
 assert b[0x12cf:0x12d1]==bytes.fromhex('d9 3f') and 0x92d1+0x3f==0x9310
 assert b[0x12c1:0x12c3]==bytes.fromhex('db 4a') and 0x92c3+0x4a==0x930d
 assert b[0x1330:0x1333]==bytes.fromhex('c4 d5 1d')
 def expected(x,f,c5):
  y= x//2 + (b[0x7e58]*x)//256
  source='fallback206' if y<37 else 'mid' if y<132 else 'normal' if y<=235 else 'overrange_flag'
  d=206 if source=='fallback206' else y
  mode=(f&~72)|64*(d<=139)
  fault=source in ('fallback206','overrange_flag') or (source=='mid' and bool(f&128))
  if fault or(source=='mid' and f&8):mode|=8
  return y,d,mode,(c5&~16)|16*(d<=139),128+int(fault),source
 with (p/(n+'.csv')).open() as loc: rows=list(csv.DictReader(loc))
 keys=set()
 for r in rows:
  x,f,c5,y,d,a,b5,bd=map(int,list(r.values())[:8])
  assert (x,f,c5) not in keys;keys.add((x,f,c5))
  assert expected(x,f,c5)==(y,d,a,b5,bd,r['branch'])
  assert int(r['steps'])>12
 assert len(rows)==200
 s=(p/(n+'.log')).read_text().splitlines()
 count,ins=map(int,re.fullmatch(r'cases=(\d+) instructions=(\d+)',s[0]).groups())
 counts={a:int(v) for a,v in (line.split('=') for line in s[1:])}
 assert count==131072 and counts==dict(fallback206=19456,mid=48128,normal=53248,overrange_flag=10240)
 report[n]=dict(cases=count,instructions=ins,traced=len(rows),categories=counts)
 assert report[n]==report['b20']
t={k:sum(r[k] for r in report.values()) for k in ('cases','instructions','traced')}
(p/'report.json').write_text(json.dumps(dict(total=t,roms=report),indent=2)+'\n')
print(t)
