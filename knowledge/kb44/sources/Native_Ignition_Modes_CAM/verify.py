from pathlib import Path
from csv import DictReader
from collections import Counter,defaultdict
import json,bisect
p=Path('.')
def load(d,f):
 with (d/(f+'.csv')).open() as inp:return list(DictReader(inp,delimiter=';'))
def n(q,k):return int(q[k])
def by(rows,pc):return [q for q in rows if q['pc']==q['exec']==pc]
def hist(xs,key):return dict(sorted(Counter(key(q) for q in xs).items()))
def span(xs,key):
 a=[key(q) for q in xs];return [min(a),max(a)]
report={};tot=Counter(); stable=7000000
for name,f in [('b20','../stock25/b20/7951.bin'),('b25','../stock25/b25/7951.bin'),('cfaf','../temp_audit/7951.bin')]:
 rom=Path(f).read_bytes()
 assert rom[0x616c:0x6172].hex() != '' # full stock binary present for ROM-dependent gates
 thr=rom[0x6a4b]; report[name]={}
 ds=[]
 for md in ('hold','step','high'):
  c=Counter(); g=Counter(); cpair=Counter()
  d=p/f'v3-{md}-{name}';ref=p/f'ref-{md}-{name}'
  su=(d/'summary.txt').read_text()
  assert all(x in su for x in ('status=limit steps=2500000','wd=0','HSI_lost=0','HSI_late=0','software_resets=0','HSO_overwrite=0','ROM_check=PASS'))
  if ref.is_dir():
   for f2 in ref.iterdir(): assert f2.read_bytes()==(d/f2.name).read_bytes(),str(f2)
   c['observer_unchanged']+=len(list(ref.iterdir()))
  r=[x for x in load(d,'native_ign') if x['pc']==x['exec']]
  z=None
  for q in r:
   pc=q['pc']; t=n(q,'cycle')
   if pc=='a2a1': z=(q,[])
   if pc=='a3da' and z:z[1].append(n(q,'w1a'))
   if pc=='a3e6':
    assert n(q,'w20_after')==(n(q,'w20')-n(q,'b49'))&65535
    c['native_table_subtractions']+=1
   if pc=='a386':
    assert 0x8000<=n(q,'w20')<=0x80ff and n(q,'ad_after')==n(q,'w20')&255
    c['rad_publication']+=1
    if z and t>=stable:
     req=n(z[0],'b6')&2 or n(z[0],'c5')&2 or n(z[0],'b7')&8
     if req:
      assert z[1]==[0x824e,0x8258],(name,md,t,z)
     else:
      assert z[1][0]==0x8254
      assert (0x8256 in z[1])==bool(n(z[0],'d2')>=thr)
     g['+'.join(f'{v:04x}' for v in z[1])]+=1
   if pc in ('e5b9','e5dd'):
    a=n(q,'af'); b=n(q,'r39')
    assert n(q,'af_after')==((a+b if pc=='e5b9' else a-b)&255)
    c['raf_up' if pc=='e5b9' else 'raf_down']+=1
   if pc in ('e5c6','e5e9'):
    assert n(q,'af_after')==n(q,'ad')
    c['raf_snap']+=1
   if pc=='e5ec':
    assert n(q,'3a_after')&255==n(q,'af')
    c['raf_to_r3a']+=1
   if pc=='e745':
    assert n(q,'ae_after')==n(q,'3a')&255
    c['rae_publication']+=1
   if pc=='e74f':
    assert (n(q,'3e')-n(q,'3a'))%160==0
    assert n(q,'3a_after')==(n(q,'3e')-n(q,'445a'))&65535
    c['raw_two_edges']+=1
  assert set(g)=={'hold':{'824e+8258'},'step':{'8254+825a'},'high':{'8254+8256+825a'}}[md],(md,g)
  so=load(d,'hso'); cs=[]; fires=[]; si={}; holding=None
  rt={'dd09':by(r,'dd09'),'dd12':by(r,'dd12')}; tmap={(q['pc'],n(q,'cycle')):q for v in rt.values() for q in v}
  for x in so:
   pc=x['pc']; k=x['kind']; t=n(x,'cycle'); cmd=n(x,'cmd'); target=n(x,'target'); sl=n(x,'slot')
   if k=='C':
    holding=x
    if pc in rt:
     q=tmap[(pc,t)]
     assert (cmd,target)==((112,n(q,'94')) if pc=='dd09' else (32,(n(x,'now')+4)&65535))
     cs.append((pc,t));c['commit_'+pc]+=1
   elif k=='P':
    assert holding and (cmd,target)==(n(holding,'cmd'),n(holding,'target'))
    si[sl]=holding;holding=None
   elif k=='F':
    assert target==n(x,'now') and (cmd,target)==(n(si[sl],'cmd'),n(si[sl],'target'))
    cp=si[sl]['pc']
    if cp in rt:
     c['fire_'+cp]+=1
     fires.append((x,si[sl]))
  events=by(r,'ddeb'); etimes=[n(q,'cycle') for q in events]
  io=[x for x in load(d,'out6041') if x['pc']=='ddeb']
  assert len(events)==len(io)
  for q,x in zip(events,io,strict=True):assert n(q,'a6')==n(x,'byte') and n(q,'cycle')==n(x,'cycle')
  c['ddeb_real_port_matches']=len(io)
  ep={}
  for x,h in fires:
   now=n(x,'cycle');pc=h['pc']; q=tmap[(pc,n(h,'cycle'))]
   j=bisect.bisect_left(etimes,now)
   if j==len(etimes):
    c['unmatched_fire_at_stop_'+pc]+=1;continue
   a=events[j]; dt=n(a,'cycle')-now
   assert dt<1024
   role='set' if (n(a,'96')>>8)&16 else 'clear'
   if (n(a,'94'),n(a,'96'))==(n(q,'94'),n(q,'96')):
    c['fire_to_ddeb_exact_'+pc+'_'+role]+=1
    ep[n(a,'cycle')]=(pc,n(h,'target'),dt,now)
   else:c['fire_to_ddeb_changed_'+pc+'_'+role]+=1
  # Independent link across two native software queue halves. Every queue producer pair
  # is retained by its slot and pointer generation, even if the ring pointer wraps.
  qq={}; idx2={}; idx4={}; last=None; output=[]; gen_edges=defaultdict(dict)
  for q in r:
   pc=q['pc']; t=n(q,'cycle')
   if pc=='e74f':last=q
   if pc=='e803':qq[n(q,'38')]=(q,last)
   if pc=='e811':
    i=n(q,'38')
    if i in qq:
     a,w=qq[i]
     if n(a,'40')>>8==(n(q,'3c')>>8)|16 and n(a,'3e')>=n(q,'3e'):
      idx4[i]=(n(a,'3e'),n(a,'40'),a,w)
      idx2[i]=(n(q,'3e'),n(q,'3c'),q,w)
   if pc=='ddeb' and t in ep:
    cp,tm,dt,ft=ep[t]; use=idx4 if n(q,'96')>>8&16 else idx2
    t94=n(q,'94'); f96=n(q,'96')
    cand=[e for e in use.values() if e[:2]==(t94,f96)]
    if len(cand)==1:
     a,w=cand[0][2:]
     c['full_queue_cam_bus_'+cp]+=1
     if w is not None and n(w,'cycle')>=stable:
      kind='set' if n(q,'96')>>8&16 else 'clear'
      assert kind not in gen_edges[n(w,'cycle')]
      gen_edges[n(w,'cycle')][kind]=(t,t94,ft,n(w,'445a'),n(w,'ad'),n(w,'ae'))
      output.append((n(w,'ad'),n(w,'af'),n(w,'ae'),n(w,'445a'),n(q,'94'),n(q,'96'),dt))
  assert len(output)>700,(md,name,c)
  full=[(v['clear'],v['set']) for v in gen_edges.values() if set(v)=={'clear','set'}]
  assert len(full)>420 and all(y[0]>x[0] and y[1]>=x[1] and y[2]>x[2] for x,y in full)
  c['same_producer_two_confirmed_edges']=len(full)
  paired={k:span(full,lambda q:q[1][i]-q[0][i]) for i,k in enumerate(('bus_model_clocks','queue_raw_ticks','cam_model_clocks'))}
  paired['examples']=full[:3]
  tot.update(c)
  at=[q for q in by(r,'e5ec') if n(q,'cycle')>=stable]
  report[name][md]=dict(gates=dict(g),EA4B=thr,stable_RAD=span(at,lambda q:n(q,'ad')),stable_RAF=span(at,lambda q:n(q,'af')),stable_RAE=span([q for q in by(r,'e745') if n(q,'cycle')>=stable],lambda q:n(q,'ae_after')),stable_445A=span([q for q in by(r,'e74f') if n(q,'cycle')>=stable],lambda q:n(q,'445a')),commit_fire=dict(c),example_full_chain=output[:5],pair_spans=paired)
 report[name]['counts_phase_by_mode']=ds
report['totals']=dict(tot)
Path('result.json').write_text(json.dumps(report,indent=2)+'\n')
print(dict(tot))
