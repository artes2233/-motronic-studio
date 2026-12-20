from pathlib import Path as P
from csv import DictReader,DictWriter
from collections import Counter
import json,re
def load(p):
 with p.open() as f:return list(DictReader(f,delimiter=';'))
def n(q,k):return int(q[k])
def rr(a,pc):return [q for q in a if q['pc']==q['exec']==pc]
D=10914000; START=10920000
sc={'good':START,'one_rev':11100000,'five':11820000,'six':12000000,'long':15420000,'held':10**9}
W={'b20':{'one_rev','six','long','held'},'b25':{'five','six','long','held'},'cfaf':{'six','long','held'}}
p=P('.'); report={};tot=Counter()
# Input assertion: P23 and all other sources are literally unchanged. Only HSI rows are removed.
good=(p/'good.csv').read_text().splitlines()
for k,end in sc.items():
 assert (p/(k+'.csv')).read_text().splitlines()==[x for x in good if not (';HSI;' in x and START<=int(x.split(';')[0])<end)]
for name,rsts in W.items():
 report[name]={}
 for mode,end in sc.items():
  c=Counter();d=p/f'v3-{mode}-{name}';s=(d/'summary.txt').read_text(); ref=p/f'ref-{mode}-{name}'
  assert all(v in s for v in ('status=limit steps=2500000','wd=0','HSO_overwrite=0','ROM_check=PASS'))
  if ref.is_dir():
   for f in ref.iterdir():assert f.read_bytes()==(d/f.name).read_bytes(),f
   c['observer_unchanged']+=len(list(ref.iterdir()))
  reset=re.findall(r'^RST (\w+) step (\d+) cycle (\d+)$',s,re.MULTILINE)
  assert len(reset)==(mode in rsts)
  r=load(d/'speed.csv');port=load(d/'ports.csv');state=load(d/'state.csv');timer=load(d/'timer.csv');hso=load(d/'hso.csv');di=load(d/'diagnostics.csv')
  gaps=[q for q in timer if D<n(q,'cycle')<end and q['kind'] in ('H','W')]
  if mode!='good': assert not gaps
  drops=[n(q,'cycle') for q in di if q['event']=='lost']
  assert len(drops)==int(re.search(r'HSI_lost=(\d+)',s)[1])
  first_resume=next((n(q,'cycle') for q in timer if n(q,'cycle')>=end and q['kind'] in ('H','W')),None)
  if mode not in ('good','held'):assert first_resume==end+1500
  timed=lambda q: q['pc'] in ('ddeb','e3fc','e401','df4a')
  dd=[q for q in port if timed(q) and n(q,'cycle')>=D]
  assert [n(q,'4472_after') for q in rr(r,'e05b') if D<n(q,'cycle')<(end if mode!='good' else START)]==[]
  if mode!='good':
   ga=[q for q in dd if n(q,'cycle')<(first_resume or 10**9)]
   assert len(ga)==0,(name,mode,ga[:3])
   co=[q for q in hso if D<n(q,'cycle')<(first_resume or 10**9) and q['kind']=='F' and q['cmd']=='112']
   assert not co
  pre=next(q for q in reversed(state) if n(q,'cycle')<D)
  assert n(pre,'4472')==10666 and n(pre,'a8')&64 and not n(pre,'b6')&4 and not n(pre,'b7')&32
  long=[q for q in rr(r,'e05b') if n(q,'cycle')>=(first_resume or D)]
  ev=dict(last_before_gap=D,input_first_resumed=first_resume,short_window_raw=[(n(q,'cycle'),n(q,'4472_after')) for q in long[:3]],pre_raw=n(pre,'4472'))
  if mode in ('one_rev','five'):
   assert n(long[0],'4472_after')== (2666 if mode=='one_rev' else 666),(name,mode,long[:1])
  for pc,k in [('bddd','46c2'),('bdee','46c4'),('bdff','46c3')]:
   for q in rr(r,pc):
    if n(q,k+'_after')!=(n(q,k)+1)&255:c['interleaved_counter_observation']+=1
  for pc,k in [('d860','46c2'),('d8e9','46c2'),('d88a','46c4')]:
   for q in rr(r,pc):assert n(q,k+'_after')==0
  if reset:
   pc,step,t=reset[0];t=int(t); assert pc=='bd9e'
   rst=next(q for q in r if q['pc']=='bd9e' and q['next']=='2080')
   assert n(rst,'cycle')+8==t and n(rst,'cam_pre')>0 and n(rst,'queued112_pre')==1 and n(rst,'cam_after')==0
   pred=[q for q in r if q['next']=='bd9e' and q['pc']==q['exec'] and n(q,'cycle')<t][-1]
   key={'bde5':'46c2','bdf6':'46c4'}[pred['pc']]
   assert n(pred,key)==145
   last_update=[q for q in rr(r,{'46c2':'bddd','46c4':'bdee'}[key]) if n(q,'cycle')<n(pred,'cycle')][-1]
   assert n(last_update,key)==144
   assert (not drops) or min(drops)>t
   zr=next(q for q in rr(r,'87d2') if n(q,'cycle')>t)
   assert n(zr,'4472_after')==0
   zstate=next(q for q in state if q['exec']=='87d2' and n(q,'cycle')>t)
   assert n(zstate,'b6')&4 and n(zstate,'b7')&32 and not n(zstate,'a8')&64
   pend=n(rst,'94')
   restart=[q for q in rr(r,'8b83') if n(q,'cycle')>t and n(q,'4472_after')>0]
   rt=n(restart[0],'cycle') if restart else None
   assert bool(restart)==(mode!='held')
   restore_phase=[q for q in state if q['exec']=='e1cb' and n(q,'cycle')>t and n(q,'a8')&64]
   assert mode!='held' or not restore_phase
   bootport=[q for q in port if t<n(q,'cycle')<(rt or 10**9)]
   assert not [q for q in bootport if timed(q)]
   restartout={}
   if rt:
    for addr,pc in [('6040','e3fc'),('6041','ddeb'),('6009','df4a')]:
     restartout[addr]=n(next(q for q in port if q['pc']==pc and q['address']==addr and n(q,'cycle')>t),'cycle')
   rst_events=dict(rst=t,delay_from_last_before_interruption=t-D,delay_after_resume=t-first_resume if first_resume else None,pred=pred['pc'],counter=key,counter_at_rst=n(pred,key),ram_zero=n(zr,'cycle'),raw_at_RST=n(rst,'4472_after'),first_raw_after_boot=(n(restart[0],'4472_after') if rt else None),first_nonzero_after_boot=rt,acquire_phase_after_boot=(n(restore_phase[0],'cycle') if restore_phase else None),last_counter_clear={k:max(n(x,'cycle') for x in rr(r,pc) if n(x,'cycle')<t) if any(n(x,'cycle')<t for x in rr(r,pc)) else None for k,pc in [('46c2','d860'),('46c4','d88a')]},ports_before_running=dict(Counter(q['address']+'/'+q['pc']+'/'+q['byte'] for q in bootport)),resumed_outputs=restartout,initial_cam_count=n(rst,'cam_pre'),initial_cam_0x70=n(rst,'queued112_pre'),cleared_cam_count=n(rst,'cam_after'),queued_compare_target_label=pend,post_rst_drops=drops)
   ev['reset']=rst_events;c['verified_software_reset']+=1
  assert mode!='held' or not [q for q in port if timed(q) and n(q,'cycle')>=D]
  if mode in ('held','long','six'):
   assert not drops
  if mode!='held':
   ev['first_regular_bus_after_HSI']={pc:n(next(q for q in port if q['pc']==pc and n(q,'cycle')>=(first_resume or end)),'cycle') for pc in ('e3fc','ddeb','df4a')}
  ev['summary']=next(x for x in s.splitlines() if x.startswith('status='))
  report[name][mode]=ev
  tot.update(c)
report['total']=tot
P('result.json').write_text(json.dumps(report,indent=2)+'\n')
print(dict(tot))
