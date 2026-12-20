from pathlib import Path
import json,csv,collections
d=Path(__file__).resolve().parent
root=d.parent.parent
report={}
startup=['8ef2','8f05','8f17','8f29','8f3c','8f53','8f60','8f6d','8f7f']
regular=['df00','df05','e22d','e3fc','e401','e504','e509','e622','e627']
for n in ('b20','b25','cfaf'):
 p=root/'coord51'/'final'/n
 iso={int(r['d5']):int(r['expected_q8']) for r in csv.DictReader((d/f'{n}.csv').open())}
 events=[]
 for line in (d/f'{n}.native.csv').read_text().splitlines():
  _,instr,cycle,pc,*raw=line.split(',')
  assert len(raw)==15
  pre,nxt,post=[int(i,16) for i in raw[:7]],raw[7],[int(i,16) for i in raw[8:]]
  events.append((int(cycle),pc,nxt,pre,post))
 cnt=collections.Counter()
 excluded=0; there=None
 for t,pc,nxt,pre,post in events:
  if pc=='964c' and nxt=='363d':there=pre[0]
  if pc=='964f':
   if nxt!='9654':excluded+=1;continue
   assert there is not None and pre[4]==iso[there] and (iso[there]>>8)==post[6]
   cnt['native_map_store']+=1
  if pc in ('8f0a','e8fd') and nxt in ('8f0f','e902'):
   assert post[2 if pc=='8f0a' else 3]==pre[6]
   cnt['native_direct_read']+=1
  if pc=='8f17' and nxt=='8f1c':
   assert pre[2]==pre[6]
   cnt['native_startup_direct_write']+=1
   startup_v=pre[6]
  if pc in ('e8fd','e90a'):cnt['native_alternate_hit']+=1
 bus=[r for r in csv.DictReader((p/'bus.csv').open(),delimiter=';') if r['rw']=='W' and r['address_hex']=='6040']
 assert [r['pc_hex'] for r in bus[:9]]==startup and int(bus[2]['byte_hex'],16)==startup_v
 assert len(bus[9:])%9==0
 for off in range(9,len(bus),9):
  assert [r['pc_hex'] for r in bus[off:off+9]]==regular
 cnt['regular_frames']=len(bus[9:])//9
 report[n]={'counts':dict(cnt),'deferred_instructions':excluded,'startup_4649_hex':f'{startup_v:02x}'}
print(json.dumps(report,indent=2))
(d/'native_report.json').write_text(json.dumps(report,indent=2)+'\n')
