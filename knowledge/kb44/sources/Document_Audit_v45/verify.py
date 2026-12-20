import csv, gzip, json, hashlib
from pathlib import Path
p=Path(__file__).resolve().parent
out={}
for name,file in [('b20','stock25/b20/7951.bin'),('b25','stock25/b25/7951.bin'),('cfaf','temp_audit/7951.bin')]:
 rom=Path(file).read_bytes()
 tbl=rom[0x6efc:0x6f1c];assert tbl[:2]==bytes([0x27,15])
 x=[256-sum(tbl[2+i:17]) for i in range(15)]; y=tbl[17:]
 def lut(a):
  if a<=x[0]: return y[0]
  if a>=x[-1]: return y[-1]
  i=next(i for i in range(len(x)-1) if x[i]<=a<x[i+1])
  return (y[i]*256-(y[i]-y[i+1])*256*(a-x[i])//(x[i+1]-x[i]))>>8
 data={}
 with gzip.open(p/(name+'.csv.gz'),'rt') as f:
  for r in csv.DictReader(f):
   a,b,f,da,db,sa,sb,d0,d4,status,n=map(int,r.values())
   assert (a,f) not in data and f in (0,128) and b==(529*a+366)%1024
   assert (da,db,sa,sb)==(a,b,a//4,b//4)
   a8,b8=lut(sa),lut(sb)
   i=a8>251; e=b8>251 or (b8<18 and not i and a8>64)
   assert d0==(144 if i else a8)
   assert d4==((217 if f else d0) if e else b8)
   assert status==f+2*i+e
   data[a,f]=r
 assert len(data)==2048
 raw8same=[a for a in range(1024) if data[a,0]['D4']!=data[a,128]['D4']]
 assert raw8same
 ambiguous0=[r for (a,f),r in data.items() if f==0 and r['D0']=='144']
 assert {int(r['status'])&2 for r in ambiguous0}=={0,2}
 symbols=['T_NTC','Motortemperatur','Ansauglufttemp']
 report=json.loads(Path('agent_online47/prg_report.json').read_text())['DME31']['matrix']
 for label,sel in [('Motortemperatur','0x08'),('Ansauglufttemp','0x07')]:
  assert [report[label][k] for k in ('QUELLE','ZELLE','ORD','FAKT_A')]==['ADC',sel,'HL','T_NTC']
 out[name]={'cases':len(data),'instructions':sum(int(r['steps']) for r in data.values()),'same_raw_D4_varies':len(raw8same),'same_raw_example':[data[raw8same[0],0],data[raw8same[0],128]],'D0_144_examples':[next(r for r in ambiguous0 if int(r['status'])&2==flag) for flag in [0,2]],'table_sha256':hashlib.sha256(tbl).hexdigest()}
 assert out[name]==out['b20']
(p/'report.json').write_text(json.dumps(out,indent=2)+'\n')
print(json.dumps(out['b20'],indent=2))
