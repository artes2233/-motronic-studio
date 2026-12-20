from pathlib import Path
import csv,collections,json
p=Path(__file__).resolve().parent
root=p.parent
reports={}
for n in ['b20','b25','cfaf']:
 rom=(root/('temp_audit' if n=='cfaf' else 'stock25/'+n)/'7951.bin').read_bytes()
 d=p/f'native_{n}';ref=root/f'coord51/final/{n}'
 for fn in ref.iterdir(): assert (d/fn.name).read_bytes()==fn.read_bytes(),fn
 cnt=collections.Counter();irq=collections.Counter();descs=collections.Counter();start=None;res=None;last445e=0
 for rr in csv.DictReader((d/'ignition.csv').open(),delimiter=';'):
  pc,nxt=rr['pc'],rr['next']
  if nxt in ('8009','800d','8015'):
   irq[nxt]+=1;continue
  r={k:int(v) for k,v in rr.items() if k not in ('pc','next')}
  cnt[pc]+=1
  if pc=='a2a1':
   assert start is None
   assert not (r['b6']&7 or r['b7']&8 or r['c5']&2 or r['c7']&4)
   start=r;res=r['r20'];lst=[]
  elif pc=='a3dd':
   assert start
   ptr=r['r1a']-2; lst.append(ptr);descs[f'{ptr:04x}']+=1
   res=(res+30-r['r49'])&65535
  elif pc=='a383':
   assert start
   assert lst[0]==0x8254
   assert lst==[0x8254]+([0x8256] if start['d2']>=rom[0x6a4b] else [])+([0x825a] if start['cd']<=rom[0x6a49] and start['d2']<=rom[0x6a4a] else [])
   assert all(v==30 for v in rom[0x6a4d:0x6a55])
   res=max(0x8000,min(0x80ff,res))
   assert r['r20']==res and nxt=='a386'
   start=None
  elif pc=='a386':assert r['rad_after']==res&255 and r['r20']==res
  elif pc in ('a3cc','a3cf'):
   assert r['raf_after' if pc=='a3cc' else 'rae_after']==r['r20']&255
  elif pc=='d32f':last445e=r['ram445e_after']
  elif pc=='e657':
   assert r['r3c_after']==r['ram445e']==last445e
   cnt['e657_nonzero']+=bool(last445e)
  elif pc=='e745':assert r['rae_after']==r['r3a']&255
  elif pc in ('a314','a323','e747'):raise AssertionError(pc)
 assert start is None and cnt['a2a1']==cnt['a383']==cnt['a386']
 reports[n]={'natural':dict(cnt),'descriptors':dict(descs),'irq_deferrals':dict(irq),'baseline_files':len(list(ref.iterdir()))}
(p/'report.json').write_text(json.dumps(reports,indent=2)+'\n')
print(json.dumps(reports,indent=2))
