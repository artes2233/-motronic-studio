from pathlib import Path
import csv
from statistics import median
files=sorted(Path('logs').glob('*.csv'))
assert len(files)==18
with open('results.csv','w') as f:
 w=csv.writer(f)
 w.writerow('rom echo policy attempts overruns poll_count poll_flag0 parser replies aa55 max_clear_to_send median_clear_to_send'.split())
 for file in files:
  rom,echo,policy=file.stem.split('_')
  rows=list(csv.DictReader(file.open()))
  assert rows[-1]['event']=='end'
  a=[r for r in rows if int(r['tick'])>=3500000]
  def obs(k):return [r for r in a if r['event']==k]
  req=obs('request');rx=obs('RX');drop=obs('discard');poll=obs('poll')
  tx=bytes(int(x['value'],16) for x in obs('TX'))
  replies=sum(tx[i:i+4]==bytes.fromhex('5b2c5801') and sum(tx[i+1:i+5])%256==tx[i+5] for i in range(len(tx)-5))
  aa=sum(tx[i:i+2]==bytes.fromhex('aa55') and sum(tx[i+2:i+25])%256==tx[i+25] for i in range(len(tx)-25))
  assert aa>0 and replies==0 and not obs('parser')
  assert len(poll)>0 and all(x['flag480b']=='1' and int(x['value'],16)&32 for x in poll)
  assert all(x['busy']=='0' for x in req)
  over=int(rows[-1]['overruns'])
  spans=[]
  start=None
  for x in a:
   if x['event']=='discard':start=int(x['tick'])
   if x['event']=='send' and start:
    spans.append(int(x['tick'])-start);start=None
  if policy=='passive' or (policy=='guarded' and echo=='0'):assert not req and over==0
  else:
   assert [x['value'] for x in req]==['52','2c','58','01','27']*3
   if echo=='0':
    assert over==0 and all([v['value'] for v in rr]==[v['value'] for v in req] for rr in (rx,drop))
    assert all(x['value']=='68' for x in poll if int(x['value'],16)&64)
   else:
    assert over==15
    if policy=='guarded':
     for i,x in enumerate(a):
      if x['event']=='request':
       y=next(z for z in a[i+1:] if z['event'] in ('TX','RX'))
       assert x['flag480b']=='0' and x['rx_pending']=='0' and y['event']=='TX' and int(y['overruns'])==1+int(x['overruns'])
  w.writerow([rom,echo,policy,len(req),over,len(poll),sum(x['flag480b']=='0' for x in poll),len(obs('parser')),replies,aa,max(spans or [0]),median(spans or [0])])
