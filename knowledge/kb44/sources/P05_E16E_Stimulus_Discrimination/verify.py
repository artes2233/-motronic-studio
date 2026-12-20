from pathlib import Path as P
from csv import DictReader
from collections import Counter
import json,re
def load(p):
 with p.open() as f:return list(DictReader(f,delimiter=';'))
def n(q,k):return int(q[k])
cases='fill160:0:b20 fill160:40000:b20 fill160:80000:b20 fill160:160000:b20 tile:80000:b20 finite:80000:b20 crank_end:80000:b20 cam_end:80000:b20 fill50:80000:b20 fill160:0:b25 fill160:0:cfaf'.split()
res={};ct=Counter()
byin={m:[x.split(';') for x in P(m+'.csv').read_text().splitlines()] for m in ('fill160','tile','crank_end','cam_end','finite','fill50')}
def non(m,exclude):return [x for x in byin[m] if x[1] not in exclude]
assert non('fill160',{'HSI'})==non('tile',{'HSI'})
assert non('crank_end',{'HSI'})==non('tile',{'HSI'})
assert non('cam_end',{'P23'})==non('tile',{'P23'})
assert all(x[1]!='HSI' or int(x[0])<160000000 for x in byin['finite'])
assert [x for x in byin['tile'] if int(x[0])<160000000]==[x for x in byin['fill160'] if int(x[0])<160000000]
hx=[int(x[0]) for x in byin['fill160'] if x[1]=='HSI' and int(x[0])>=160000000]
assert all(b-a==3000 for a,b in zip(hx,hx[1:]))
tx=[int(x[0]) for x in byin['tile'] if x[1]=='HSI' and int(x[0])>=160000000]
assert {b-a for a,b in zip(tx,tx[1:])}=={3000,15000}
for a in cases:
 mode,gap,name=a.split(':');d=P(f'v3-{mode}-{gap}-{name}');ref=P(f'ref-{mode}-{gap}-{name}')
 sm=(d/'summary.txt').read_text()
 assert all(v in sm for v in ('wd=0','HSI_lost=0','HSI_late=0','overruns=0','collisions=0','ROM_check=PASS'))
 if ref.is_dir():
  for f in ref.iterdir(): assert f.read_bytes()==(d/f.name).read_bytes(),f
  ct['observer_equal_files']+=len(list(ref.iterdir()))
 rs=[q for q in load(d/'e16e.csv')]
 ep=[q for q in rs if q['pc']==q['exec']=='e126' and q['next']=='e129']
 assert any((n(q,'2e'),n(q,'30'),n(q,'32'),n(q,'4472'))==(375,1125,375,5333) for q in ep)
 rst=[q for q in rs if q['pc'] in ('e16e','bd7e') and q['next']=='2080']
 snap=load(d/'snapshot_read.csv')
 expect='e16e' if mode.startswith('fill') else 'bd7e' if mode in ('finite','crank_end') else None
 assert [q['pc'] for q in rst]==([expect] if expect else []),(a,rst)
 assert ('software_resets='+str(bool(expect)*1)) in sm
 if gap=='0':assert not snap and 'UART_bytes=0' in sm
 else:assert len(snap)>0
 if expect:
  dtx=[q for q in load(d/'diagnostics.csv') if q['event']=='reset']
  assert len(dtx)==1 and dtx[0]['pc_hex']==expect and n(dtx[0],'cycle')==n(rst[0],'cycle')+8
  out={'software_reset_pc':expect,'software_reset_cycle':n(dtx[0],'cycle'),'before_rst':rst[0]}
  if expect=='e16e':
   i=rs.index(rst[0]);start=max(j for j in range(i) if rs[j]['pc']=='e126'); s=rs[start:i]
   take=lambda pc,nextpc=None:next(q for q in s if q['pc']==q['exec']==pc and (nextpc is None or q['next']==nextpc))
   bad=take('e126','e129')
   assert (n(bad,'2e'),n(bad,'30'),n(bad,'32'),n(bad,'4472'),n(bad,'limit'))==(375,375,375,5925,2080)
   assert n(take('e12c'),'after38')==187
   take('e132','e16f');take('e178','e183');take('e18c','e139');take('e143','e145')
   pre=take('e158','a72f'); assert n(pre,'54')==0x2843
   tail=take('e15b','e15f');assert n(tail,'target')==(n(tail,'58')-1)&65535 and n(tail,'aftertarget')==0
   fl=take('e167','e16c');assert n(fl,'after400e')==n(fl,'400e')|1
   take('e16d','e16e')
   out |= {'predicates':{pc:take(pc) for pc in ('e126','e132','e178','e18c','e143','e158','e15b','e167')},'speed_5925_vs_limit_2080':True}
  else:
   q=[q for q in rs if q['next']=='bd7e' and q['pc']==q['exec']=='bd7c']
   assert q
   out['predecessor']=q[-1]
 else:
  assert not any(q['pc']=='e15b' for q in rs)
  out={'software_reset_pc':None}
 out.update(snapshot_replies=len(snap),first_status=sm.splitlines()[0])
 res[a]=out;ct['verified_trials']+=1
res['totals']=ct
P('result.json').write_text(json.dumps(res,indent=2)+'\n')
for case,q in res.items():
 if case!='totals':print(case,q['software_reset_pc'],q.get('software_reset_cycle'),q['snapshot_replies'])
print(ct)
