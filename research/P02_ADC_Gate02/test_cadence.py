import csv,io,json,sys,zipfile,hashlib,collections
from pathlib import Path
from cadence_gate import audit,sha
PIN='d11b96cbc2e2659720b7ac1aee0a4ba4c6e2e5ec7e9fea2e169127f889096286'
p=Path(sys.argv[1]);assert sha(p.read_bytes())==PIN
n=0
with zipfile.ZipFile(p) as z:
 assert z.testzip() is None
 for line in z.read('SHA256SUMS').decode().splitlines():
  h,name=line.split(maxsplit=1);assert sha(z.read(name.lstrip('*').removeprefix('./')))==h
 for k in ('base','adc','rpm'):
  t,a,e=[z.read(k+'/'+f) for f in ('scenario.csv','adc_conversions.csv','exchange.csv')]
  r=audit(k,t,a,e);assert r['status']=='STRUCTURE_CONSISTENT',r['errors'][:4]
  # Independent split and comparison, without gate state machine.
  rows=list(csv.DictReader(io.StringIO(a.decode()),delimiter=';'))
  c=collections.Counter(x['pc'] for x in rows);assert dict(c)==r['counts']
  primary=[int(x['cycle']) for x in rows if x['pc']=='da4e'];secondary=[int(x['cycle']) for x in rows if x['pc']=='dabe']
  assert len(primary)==len(secondary)==4495
  assert dict(collections.Counter(y-x for x,y in zip(primary,secondary)))==r['pair_delay_counts']
  gaps=[y-x for x,y in zip(primary,primary[1:])];assert (min(gaps),max(gaps))==(r['primary_interval_min'],r['primary_interval_max'])
  f=sum(x['length']=='5' for x in csv.DictReader(io.StringIO(e.decode()),delimiter=';'));assert f==c['db12']==r['five_byte_frames']
  print(k,'PASS',r['rows'],r['counts'],r['pair_delay_counts'],min(gaps),max(gaps),'frames',f);n+=1
  Path(k+'.json').write_text(json.dumps(r,indent=2)+'\n')
  lines=a.splitlines(keepends=True);pidx=next(i for i,s in enumerate(lines) if b';da4e;' in s and i>100);sidx=pidx+1;assert b';dabe;' in lines[sidx];didx=next(i for i,s in enumerate(lines) if b';db12;' in s and i>100)
  for name,idxs in [('remove primary',{pidx}),('remove secondary',{sidx}),('remove both',{pidx,sidx}),('remove DB12',{didx}),('truncate final',{len(lines)-1})]:
   b=b''.join(s for i,s in enumerate(lines) if i not in idxs);assert audit(k,t,b,e)['status']=='DEVIATION';print(k,name,'PASS');n+=1
  b=lines.copy();parts=b[sidx].decode().strip().split(';');parts[2]=str(8 if parts[2]!='8' else 9);b[sidx]=(';'.join(parts)+'\n').encode();assert audit(k,t,b''.join(b),e)['status']=='DEVIATION';print(k,'wrong command PASS');n+=1
  b=lines.copy();b.insert(pidx,b[pidx]);assert audit(k,t,b''.join(b),e)['status']=='DEVIATION';print(k,'duplicate row PASS');n+=1
  b=e.splitlines(keepends=True);i=next(i for i,s in enumerate(b) if i and s.split(b';')[1]==b'5');del b[i];assert audit(k,t,a,b''.join(b))['status']=='DEVIATION';print(k,'missing frame PASS');n+=1
  try:audit(k,t+b'\n',a,e);raise AssertionError('accepted foreign tape')
  except ValueError:pass
  print(k,'wrong tape SHA PASS');n+=1
print('TOTAL',n,'PASS; all archive checks and independent calculation PASS')
