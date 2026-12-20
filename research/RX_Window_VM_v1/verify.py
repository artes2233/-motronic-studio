"""Reconstruct frames solely from outgoing bytes, then join to input and guest logs."""
import csv
from pathlib import Path
from collections import Counter
def rows(file):
 with open(file) as f:return list(csv.DictReader(f))
def verify(row):
 key='_'.join(list(row.values())[:6])
 r=rows(Path('traces')/(key+'.csv'))
 events=Counter(x['event']for x in r)
 tx=[(int(x['tick']),int(x['value'])) for x in r if x['event']=='TX']
 wire=bytes(x[1] for x in tx)
 i=0
 frames=[];replies=[]
 while i<len(tx):
  if wire[i]==170:
   if len(tx)-i<26:break
   assert wire[i+1]==85 and sum(wire[i+2:i+25])%256==wire[i+25],key
   frames.append(tx[i+25][0]);i+=26
  elif wire[i]==91:
   assert wire[i:i+6]==bytes.fromhex('5b2c580155da'),key
   replies.append(tx[i+5][0]);i+=6
  else:raise ValueError((key,i,wire[i]))
 assert len(frames)==int(row['frames']) and len(replies)==int(row['received'])==events['guest_read']
 assert not int(row['invalid']) and not int(row['unexpected']) and not int(row['wrong'])
 assert abs(float(row['hz'])-8e6*(len(frames)-1)/(frames[-1]-frames[0]))<0.0001
 if row['plan']=='idle':return
 if row['win_ms']=='0':
  assert not replies and events['parser']==0 and events['parse']==0
  return
 indices=[i for i,x in enumerate(r) if x['event'] in ('request','truncated','bad_xor')]
 assert len(indices)==int(row['limit'])
 if row['plan']=='fault':
  assert events['truncated']==events['bad_xor']==events['abandon_partial']==8
  assert sorted(int(x['aux']) for x in r if x['event']=='truncated')==[1,1,2,2,3,3,4,4]
 for j in indices:
  action=r[j]['event']
  t=int(r[j]['tick']);assert t in frames
  end=frames[frames.index(t)+1]
  block=[]
  for item in r[j+1:]:
   if int(item['tick'])>=end:break
   block.append(item)
  guest=[x for x in block if x['event']=='guest_read']
  client=[int(x['value']) for x in block if x['event']=='client_byte']
  observed=[v for v in replies if t<v<end]
  if action=='request':assert client==[82,44,88,1,39]
  else:assert not observed and not guest
  if row['gap_ms']=='7' and action=='request' and row['plan']!='long':assert len(observed)==1
  if observed:
   assert len(observed)==len(guest)==1 and guest[0]['value']=='85'
   assert max(int(x['tick']) for x in block if x['event']=='client_byte') < int(guest[0]['tick']) < observed[0]
   assert [int(x['value']) for x in block if x['event']=='parse']==client
for fn in ['results.csv','long.csv']:
 data=rows(fn)
 assert len(data)==(36 if fn=='results.csv' else 6)
 for row in data:verify(row)
 print(fn,len(data),'OK')
 for k in sorted(set((x['plan'],x['win_ms'],x['gap_ms']) for x in data)):
  a=[x for x in data if (x['plan'],x['win_ms'],x['gap_ms'])==k]
  print(k,{f:sum(int(x[f]) for x in a) for f in ['attempts','received','missed','overruns','frames']},'Hz',min(float(x['hz'])for x in a),max(float(x['hz'])for x in a))
