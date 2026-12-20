# Independently stream raw records; no import of analyzer.
import csv,json,hashlib,collections
from pathlib import Path
P=Path(__file__).resolve().parent
H=lambda p:hashlib.sha256(p.read_bytes()).hexdigest()
report=json.loads((P/'report.json').read_text())
for n,target,wantflag,want4649 in [('base',444,64,179),('high',650,0,87),('low',250,64,179)]:
 d=P/n; r=report['runs'][n]; s=(d/'summary.txt').read_text(); assert all(k in s for k in ('status=complete','resets=0','watchdog=0','HSI_lost=0','HSO_overwrite=0','overruns=0','collisions=0','ROM_check=PASS','final_4472_raw=8000','final_CD_raw=50'))
 for name,h in r['files'].items(): assert H(d/name)==h
 events=[(int(t),k,int(i),int(v)) for t,k,i,v in csv.reader((d/'scenario.csv').open(),delimiter=';')]; base=[(int(t),k,int(i),int(v)) for t,k,i,v in csv.reader((P/'base/scenario.csv').open(),delimiter=';')]; assert [x for x in events if not (x[1]=='ADC' and x[2]==3 and x[0]>0)]==base
 assert [x for x in events if x[1]=='ADC' and x[2]==3 and x[0]>0]==([] if n=='base' else [(18000000,'ADC',3,target),(27000000,'ADC',3,444)])
 with (d/'adc_conversions.csv').open() as f:
  next(f); sample={int(t)+328:int(raw)//4 for t,pc,c,sel,raw in csv.reader(f,delimiter=';') if int(c)==11 and pc=='dabe'}
 obs=P/('obs_'+n)/'ram_access.csv'; assert H(obs)==r['ram_access_sha']; seen=0;last=None;cons=0; flags=[]; outs=[]
 with obs.open() as f:
  next(f)
  for t,pc,addr,val,op in csv.reader(f,delimiter=';'):
   t=int(t);val=int(val)
   if addr=='463e':
    if op=='W': assert pc=='dae4' and sample.pop(t)==val; last=val;seen+=1
    else: assert pc=='92ae' and val==last;cons+=1
   if 18000000<=t<27000000 and op=='W':
    if pc=='9348' and addr=='4006':flags.append(val)
    if pc=='964f' and addr=='4649':outs.append(val)
 assert not sample and seen==899 and cons==r['consumer_count'];assert flags and set(flags)=={wantflag} and outs and set(outs)=={want4649}
 # Decode bytes directly, independently of precomputed word column.
 def frames(path):
  with path.open() as f:
   return [bytes.fromhex(x['data_hex']) for x in csv.DictReader(f,delimiter=';')]
 b,v=frames(P/'base/exchange.csv'),frames(d/'exchange.csv');assert len(b)==len(v)==446
 assert all(len(x)==len(y) and (len(x)!=5 or ((x[2]&7)==(y[2]&7) and x[3:5]==y[3:5])) for x,y in zip(b,v));assert sum(x!=y for x,y in zip(b,v))==(112 if n=='high' else 0)
 print(n,'PASS source event isolation, ADC3->RAM joins, 463E actual reads, flag/output and wire bytes')
print('PASS independent verification')
