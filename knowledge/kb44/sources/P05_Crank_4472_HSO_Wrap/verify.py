from pathlib import Path
from csv import DictReader
from collections import Counter, defaultdict
from bisect import bisect_right,bisect_left
import json
def read(p):
 with p.open() as f:return list(DictReader(f,delimiter=';'))
def n(x,k):return int(x[k])
p=Path('.'); result={};total=Counter(); cs={}
for name in ('b20','b25','cfaf'):
 result[name]={}
 for mode in ('constant','variable','varshift'):
  co=Counter(); d=p/f'v2-{mode}-{name}'; ref=p/f'ref-{mode}-{name}'
  su=(d/'summary.txt').read_text()
  assert all(s in su for s in ('status=limit steps=8800000','wd=0','HSI_lost=0','HSI_late=0','software_resets=0','HSO_overwrite=0','ROM_check=PASS')),su[:500]
  if ref.is_dir():
   for f in ref.iterdir(): assert f.read_bytes()==(d/f.name).read_bytes(),f
   co['byte_equal_baseline_files']+=len(list(ref.iterdir()))
  ti=read(d/'timer.csv');edges=[q for q in ti if q['kind'] in ('W','H')]
  times=[n(e,'cycle') for e in edges]; to_index={t:i for i,t in enumerate(times)}
  for i,e in enumerate(edges,1):
   assert n(e,'t2')==i&65535 and n(e,'old')==(i-1)&65535
   assert n(e,'t1')==times[i-1]//16&65535
  wrap=[q for q in ti if q['kind']=='W']; assert len(wrap)==1
  uw=[q for q in ti if q['kind']=='U']; assert len(uw)>100
  assert all(n(q,'cycle')%(65536*16)==0 for q in uw)
  co['native_t1_wraps']=len(uw);co['native_t2_wraps']=len(wrap)
  periods=read(p/(mode+'.periods')); pts=[n(e,'start') for e in periods]
  def phase(t):
   i=bisect_right(pts,t)-1;return (i,n(periods[i],'half')) if i>=0 else (-1,1500)
  trace=[q for q in read(d/'speed.csv') if q['pc']==q['exec']]
  w=0; last_tag=None; tags=None; speed={}; edge_hist=defaultdict(Counter); wrap_examples=[]
  for e in trace:
   t=n(e,'cycle'); pc=e['pc']
   if pc=='db8b':
    assert n(e,'92_after')==(n(e,'28')-n(e,'92'))&65535
    co['native_capture_modular_subtractions']+=1
   if pc=='e024':
    old=n(e,'4466lo')+65536*n(e,'4466hi'); new=n(e,'2a')+65536*n(e,'40'); tags=(old,new)
    if n(e,'2a')<n(e,'4466lo') and new>=old:
     co['extended_capture_cross_t1_wrap']+=1
     if len(wrap_examples)<1:wrap_examples.append((t,old,new,new-old))
   if pc=='e03c':
    v=n(e,'3c')+65536*n(e,'3e'); assert (tags[1]-tags[0])&0xffffffff==v
    co['long_32bit_elapsed_exact']+=1
    if n(e,'cycle')>2000000:
     # Timer-1 precision permits a raw edge between tick*16 and tick*16+15.
     prev=bisect_right(times,tags[0]*16+15)
     nxt=bisect_right(times,tags[1]*16+15)
     ix,h=phase(tags[0]*16); jx,h2=phase(tags[1]*16)
     if h==h2 and abs(v*16-40*h)<=15:
      edge_hist[h][nxt-prev]+=1
   if pc=='e052':
    num=n(e,'40')+65536*n(e,'42'); den=n(e,'3c')
    expected=min(65535,num//den) if den else None
   if pc in ('8b83','de84'):
    den=n(e,'92');assert den and n(e,'4472_after')==min(65535,2000000//den)
    co['native_short_speed_updates']+=1
   if pc=='e05b':
    assert expected is not None and n(e,'4472_after')==expected
    co['native_long_speed_updates']+=1
    i,h=phase(t)
    if i not in (0,1,2,3,120,121,240,241) and i>=4:
     assert n(e,'4472_after')==40000000//(40*h//16),(mode,name,t,e)
     speed[h]=n(e,'4472_after')
  assert set(speed)==({1500} if mode=='constant' else {1500,2400,900})
  assert all(set(hist)=={36,40} for hist in edge_hist.values()),edge_hist
  events=read(d/'hso.csv'); active={}; holding=None; wrap_commits=[]; gaps=defaultdict(Counter); c_t1=[]; timing=[]
  for e in events:
   t=n(e,'cycle'); k=e['kind']; sl=n(e,'slot'); cmd=n(e,'cmd'); target=n(e,'target'); now=n(e,'now')
   if k=='C':holding=e
   elif k=='P':
    assert holding is not None and (target,cmd)==(n(holding,'target'),n(holding,'cmd'))
    active[sl]=holding;holding=None
   else:
    assert k=='F' and target==now
    q=active[sl]; ct=n(q,'cycle');pc=q['pc']
    assert (target,cmd)==(n(q,'target'),n(q,'cmd'))
    if pc=='dd09':
     start=bisect_right(times,ct)
     stop=to_index[t]
     old=n(q,'now'); delta=(target-old)&65535
     # Coincident instruction/timer boundary can either precede or follow the HSI processing.
     # Verify against the timer count actually observed at commit: select the one matching index.
     if start and n(edges[start-1],'t2')!=old:
      assert n(edges[start-2],'t2')==old and times[start-1]==ct,(name,mode,q,edges[start-2:start])
      start-=1
     assert stop+1-start==delta
     co['timer2_hso_native_match']+=1
     if target<old:
      wrap_commits.append(dict(commit=ct,fire=t,old=old,target=target,edges=delta,wrap=n(wrap[0],'cycle')))
      assert ct<n(wrap[0],'cycle')<=t
     if start>0:
      _,h=phase(times[start-1]); _,h2=phase(t)
      if h==h2 and phase(times[start-1])[0] not in (119,120,239,240):
       extra=(t-times[start-1])-delta*h
       if extra>=0 and extra%(4*h)==0:
        gaps[h][extra//(4*h)]+=1
        pos=phase(t)[0]
        if t>2000000 and pos not in (119,120,239,240):timing.append((old,target,delta,extra//(4*h),h,t%16,t,ct))
    if pc=='dd12':
     assert (target-n(q,'now'))&65535==4
     assert (t//16)&65535==target and 48<t-ct<=64
     co['timer1_hso_native_match']+=1;c_t1.append(t-ct)
  assert len(wrap_commits)==1
  assert all(0 in x and 1 in x for x in gaps.values()),gaps
  out=dict(stable_raw=dict(speed),captured_edges_in_40_slots=edge_hist,examples_extended_capture=wrap_examples,wrap_crossing=wrap_commits[0],timer2_gap_classes=gaps,timer1_commit_to_fire_clocks=[min(c_t1),max(c_t1)],counts=co,summary=su.splitlines()[0])
  result[name][mode]=out
  # Event equality with an 8-clock phase translation when timer deadlines match; quantify deviations separately.
  cs[name,mode]=timing
  total.update(co)
 for mode in ('variable','varshift'):
  for h in (1500,900,2400):assert result[name][mode]['stable_raw'][h]==result[name]['variable']['stable_raw'][h]
 a={t:(old,target,delta) for old,target,delta,g,h,j,t,ct in cs[name,'variable']}
 b={t-8:(old,target,delta) for old,target,delta,g,h,j,t,ct in cs[name,'varshift']}
 both=a.keys()&b.keys()
 result[name]['shift_differential']=dict(same_firing_HSI_index=len(both),same_target_and_commit_counter=sum(a[t]==b[t] for t in both),only_unshifted_firing_edges=len(a.keys()-b.keys()),only_shifted_firing_edges=len(b.keys()-a.keys()))
result['totals']=total
Path('result.json').write_text(json.dumps(result,indent=2)+'\n')
print(dict(total))
