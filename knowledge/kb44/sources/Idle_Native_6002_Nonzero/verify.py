import csv,collections,json,re
from pathlib import Path
p=Path(__file__).resolve().parent
root=p.parent
reports={}
rows=[]
allowed={'ADC','HSI','P23','BOARD'}
for s in (p/'scenario').glob('*.csv'):
 assert all(l.split(';')[1] in allowed for l in s.read_text().splitlines()),s
for d in sorted((p/'final').iterdir()):
 if not d.is_dir():continue
 romname,profile=d.name.split('_',1)
 rom=(root/('temp_audit' if romname=='cfaf' else 'stock25/'+romname)/'7951.bin').read_bytes()
 summary=(d/'summary.txt').read_text()
 assert 'status=limit steps=3200000' in summary
 assert all(k in summary for k in ('wd=0','software_resets=0','overruns=0','collisions=0','HSO_overwrite=0','HSI_lost=0'))
 cnt=collections.Counter(); irq=collections.Counter();hist=collections.Counter();d4=collections.Counter();w6002=[];b6hist=collections.Counter();pcmap=collections.Counter()
 max_acc=max_d0=max_q=0;first=None;lastq=None;add_expected=None
 threshold=max(5,rom[0x6ad7])
 for x in csv.DictReader((d/'idle_reach.csv').open(),delimiter=';'):
  pc,nxt=x['pc'],x['next']
  if nxt in ('8001','8009','800d','8015'):
   irq[nxt]+=1;continue
  r={k:int(v)for k,v in x.items()if k not in ('pc','next')}
  cnt[pc]+=1;pcmap[f'{pc}->{nxt}']+=1
  acc=r['ram44f0'];b6=r['b6'];b7=r['b7'];v27=r['r27'];clip=r['ram46d0']
  max_acc=max(max_acc,r['ram44f0_after'])
  if pc=='cd87':assert nxt==('cd8d' if b6&4 else 'cd8a')
  elif pc=='cd8a':assert nxt==('cd8d' if b7&32 else 'cda9')
  elif pc=='cd8f':assert r['ram44f0_after']==0
  elif pc=='ce0d':
   assert nxt==('ce10' if v27&8 else 'ce2b')
   assert bool(v27&8)==(r['d4']>rom[0x6ad9] and bool(v27&2))
   d4[r['d4']]+=1
  elif pc=='ce10':assert nxt==('ce2b' if b6&8 else 'ce13')
  elif pc=='ce13':assert nxt==('ce3c' if b6&1 else 'ce16')
  elif pc=='ce26':assert nxt==('ce87' if v27&64 else 'ce29')
  elif pc=='cf19':assert nxt=='cf1e'
  elif pc in ('cf29','ce9d','ceb1'):
   assert nxt=='cffc' and add_expected is None
   if pc=='cf29':assert (r['ram44de']>>8)>=rom[0x6ad6]
   assert r['r1c']==int.from_bytes(rom[0x6a32:0x6a34],'little')
   add_expected=min(65535,acc+r['r1c'])
  elif pc=='d007':
   assert add_expected==r['ram44f0_after'];add_expected=None
  elif pc=='cf31':assert (r['ram44de']>>8)<rom[0x6ad6]
  elif pc=='cfbd':
   assert nxt=='cfc2'
   q=((acc>>8)*clip)>>8
   max_q=max(max_q,q);max_d0=max(max_d0,clip);b6hist[b6]+=1
   val=q if q>=threshold and not b6&8 else 0
   assert r['ram46d1_after']==val
   lastq=val
   if val and first is None:first={**r,'q':q}
  elif pc=='cfde':
   assert nxt=='cfe3'
   value=r['r1c']&255
   assert value==r['ram46d1']==lastq and not r['be']&4
   w6002.append(value);hist[value]+=1
 bus=list(csv.DictReader((d/'bus.csv').open(),delimiter=';'))
 f=[k for k in bus if k['rw']=='W' and k['address_hex']=='6002' and k['pc_hex']=='cfde']
 assert [int(k['byte_hex'],16)for k in f]==w6002
 nz=[k for k in f if k['byte_hex']!='0']
 if nz: assert first is not None and int(nz[0]['byte_hex'],16)==first['q']
 reports[d.name]={'cycles':int(re.search(r'cycles=(\d+)',summary)[1]),'d4':dict(d4),'max_44f0':max_acc,'max_46d0':max_d0,'max_q':max_q,'threshold':threshold,'counts':dict(cnt),'branches':dict(pcmap),'b6':dict(b6hist),'irq':dict(irq),'writes_cfde':len(f),'nonzero_cfde':len(nz),'hist':dict(hist),'first_nonzero_cfbd':first,'first_nonzero_bus':nz[0] if nz else None}
 rows.append([d.name,len(f),len(nz),max(hist,default=0),max_acc,max_q,threshold,','.join(str(k) for k in sorted(d4)),cnt['cf29'],cnt['ce9d'],cnt['ceb1'],cnt['d007']])
assert len(reports)==18 and sum(v['nonzero_cfde'] for v in reports.values())==1122
(p/'report.json').write_text(json.dumps(reports,indent=2)+'\n')
with (p/'profiles.csv').open('w') as f:
 w=csv.writer(f);w.writerow(['profile','writes','nonzero','max_raw','max_44f0','max_q','q_floor','d4','add_cf29','add_ce9d','add_ceb1','add_d007']);w.writerows(rows)
print('all 18 runs PASS',sum(v['writes_cfde'] for v in reports.values()),'matched CFDE',sum(v['nonzero_cfde'] for v in reports.values()),'nonzero')
