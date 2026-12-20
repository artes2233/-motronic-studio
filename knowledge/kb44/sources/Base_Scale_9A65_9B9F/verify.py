from pathlib import Path
import csv, json, hashlib, collections,re
p=Path(__file__).resolve().parent
root=p.parent
res={}
for n in ('b20','b25','cfaf'):
 d=p/f'native_{n}'; ref=root/f'coord51/final/{n}'
 rom=(root/('temp_audit' if n=='cfaf' else 'stock25/'+n)/'7951.bin').read_bytes()
 for f in ref.iterdir():assert (d/f.name).read_bytes()==f.read_bytes(),f
 expectpc={'9a65':'9a6a','9ae0':'9ae3','9b06':'9b09','9b9a':'9b9f','9b9f':'9ba4'}
 event={}; threshold=collections.Counter();irq=collections.Counter(); complete=0
 def hx(v):return int(v,16)
 def bn(v,t,s):return min(5,max(0,v-t)>>s)
 for rr in csv.DictReader((d/'base_scale.csv').open(),delimiter=';'):
  pc,nextpc=rr['pc'],rr['next']
  if nextpc!=expectpc[pc]:
   assert nextpc in ('8009','800d','8015')
   irq[nextpc]+=1;continue
  r={k:int(v) for k,v in rr.items() if k not in ('pc','next')}
  assert pc not in event
  event[pc]=r
  if pc!='9b9f':continue
  a,t,s,o,z=[event[k] for k in expectpc]
  assert a['r68']==0xea00 and a['r6a']==0xeafe and a['r6c']==0xebfa
  assert not(a['b6']&1 or a['c7']&4 or a['f']) and (a['c3']&128) and not a['y']
  addr=a['r6c']+0x29a+6*bn(a['cd'],120,3)+bn(a['d2'],76,4)
  th=rom[addr-0x8000]
  assert t['r26']==s['r26']==th and s['r48']==0
  assert (z['word44d4'],z['byte464a'],z['delay_out'],z['stored_out'])==(a['x'],a['e'],3,0)
  assert o['word44d4']==a['x'];assert z['cycle']>=o['cycle']
  threshold[th]+=1;complete+=1;event.clear()
 assert not event
 log=(p/f'{n}.log').read_text().splitlines()[0]
 assert 'errors=0' in log
 res[n]={'native_calls':complete,'native_threshold_histogram':threshold,'interrupt_deferrals':irq,'baseline_identical_files':len(list(ref.iterdir())),'bounds':log}
(p/'report.json').write_text(json.dumps(res,indent=2)+'\n')
print(json.dumps(res,indent=2))
