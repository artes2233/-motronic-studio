import csv,json,re,hashlib
from pathlib import Path
p=Path(__file__).resolve().parent/"final"
out={}
for name in ['b20','b25','cfaf']:
 d=p/name
 rr=list(csv.DictReader((d/'snapshot_read.csv').open(),delimiter=';'))
 t=list(csv.DictReader((d/'dtc_read.csv').open(),delimiter=';'))
 loads=[r for r in t if r['pc'] in ['2b10','2b16','2b1c','2b22','2b28']]
 assert len(rr)==30 and len(loads)==100
 words=[r for r in rr if r['data_hex'].strip()]
 assert len(words)==20
 key=[]
 for i,r in enumerate(words):
  rows=loads[i*5:i*5+5]
  data=bytes(int(x,16) for x in r['data_hex'].split())
  assert len(data)==5
  assert all(int(q['cycle'])<int(r['response_cycle']) for q in rows)
  for j,z in enumerate(rows):
   a=int(z['ptr'],16);index=int(z['index'],16);raw=bytes.fromhex(z['list_hex'])
   assert a==0x4012+index*6+j
   assert a<int(z['end'],16)
   assert data[j]==int(z['value'],16)==raw[a-0x4012]
  if data[0]==0x29:key.append(dict(cycle=int(r['response_cycle']),flag=data[1],freeze_cd=data[2],freeze_cb=data[3],byte4=data[4]))
 for i,r in enumerate(rr):assert int(r['seq'],16)==2*i+3
 assert len(key)==5
 txt=(d/'summary.txt').read_text()
 assert all(x in txt for x in ['status=client_done','wd=0','software_resets=0','overruns=0','collisions=0','ROM_check=PASS'])
 steps=int(re.search(r'steps=(\d+)',txt)[1])
 out[name]={'steps':steps,'commands':len(rr),'records':len(words),'record_bytes':len(loads),'ack_empty':len(rr)-len(words),'key41':key}
print(json.dumps(out,indent=2))
(p/'report.json').write_text(json.dumps(out,indent=2))
print('total steps=',sum(x['steps'] for x in out.values()))
