import csv,json,pathlib,hashlib,collections
p=pathlib.Path(__file__).parent
report={}; totals=collections.Counter()
for rom in ('b20','b25','cfaf'):
 for mode in ('control','sweep'):
  k=f'{rom}-{mode}'; rows=list(csv.DictReader((p/f'{k}.trace.csv').open(),delimiter=';'))
  for r in rows:
   for field in r.keys()-{'pc','next'}:r[field]=int(r[field])
  log=(p/f'{k}.log').read_text();assert all(s in log for s in ('steps=7000000','resets=0 wd=0 HSI_lost=0 HSO_overwrite=0','ROM_check=PASS'))
  flags=[r for r in rows if (r['old4006']^r['new4006'])&1];bd=[r for r in rows if (r['oldbd']^r['newbd'])&1 and r['pc'] in ('a6a7','a6ac')];assert len(flags)==len(bd)==(4 if mode=='sweep' else 0)
  delays=[]
  for f,b in zip(flags,bd):
   assert f['pc']=='c42e' and f['new4006']&1==b['newbd']&1 and f['cycle']<b['cycle'];delays.append(b['cycle']-f['cycle'])
  if flags:assert [r['raw463f'] for r in flags]==[0,83,255,83]
  gate=[r for r in rows if r['pc']=='cb8a'];mismatch=[r for r in gate if (r['old4006']^r['oldbd'])&1]
  assert all(r['next']==('cbb0' if r['oldbd']&1 else 'cb8d') for r in gate)
  evals=[r for r in rows if r['pc'] in ('a6a7','a6ac')]
  assert all(bool(r['newbd']&1)==bool((r['4005']&3)|(r['new4006']&13)|(r['400b']&191)|(r['400a']&3)|r['400f']) for r in evals)
  copies=[r for r in rows if r['pc']=='c323'];assert all(r['new4663']==r['d2'] and r['oldr27']&1 and not r['oldr27']&4 for r in copies)
  assert len(copies)==(374 if mode=='sweep' else 0)
  for r in rows:
   if r['pc']=='c121':assert r['newr27']==r['oldr27']|1
   if r['pc']=='c0c8':assert r['newr27']==r['oldr27']&254
  report[k]={'trace_rows':len(rows),'flag_transitions':flags,'bd_delay_osc_cycles':delays,'gate_checks':len(gate),'bd_checks':len(evals),'copy4663_checks':len(copies),'gate_disagreement':mismatch,'cbb3_hits':sum(r['pc']=='cbb3' for r in rows)}
  totals.update(gate=len(gate),bd=len(evals),copies=len(copies),disagreement=len(mismatch),flag=len(flags),instructions=7000000)
report['totals']=dict(totals);(p/'report.json').write_text(json.dumps(report,indent=2));print(json.dumps(dict(totals)));print('delays', {k:v['bd_delay_osc_cycles'] for k,v in report.items() if k!='totals'})
