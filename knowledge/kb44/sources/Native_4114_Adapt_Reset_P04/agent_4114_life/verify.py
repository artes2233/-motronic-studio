from collections import Counter
from pathlib import Path
from hashlib import sha256
import csv,json,re
p=Path(__file__).resolve().parent
e=p/'evidence';e.mkdir(exist_ok=True)
def s(x):return (x+32768)%65536-32768
def sat(x,a,b):return max(a,min(b,x))
def norm(p, q, raw_exp):
 z=p*q
 n=min(31,32-z.bit_length())
 mant=((z<<n)&0xffffffff)>>16
 return mant,(raw_exp-n+1)&255,n
def sha(f):return sha256(f.read_bytes()).hexdigest()
def prev(r,k):return r[k+'_before']
def post(r,k):return r[k+'_after']
result={}
for k in ('b20','b25','cfaf','control','adc6'):
 d=p/k
 summary=(d/'summary.txt').read_text()
 assert 'ROM_check=PASS' in summary
 valid=('software_resets=0' in summary and 'HSI_lost=0' in summary)
 if k!='adc6':assert valid,(k,summary)
 obs=Counter(); delta=Counter(); reset_hist=Counter(); zero_drift=0
 phases=[]; down=[]; reset_rows=[]
 curr=None;latest=None;sub=None;sub_after=None
 out=e/(k+'.sample_44e2.csv')
 for a in csv.DictReader((d/'lifecycle.csv').open(),delimiter=';'):
  r={x:(v if x in ('pc','next') else int(v)) for x,v in a.items()}
  pc=r['pc'];obs[pc]+=1
  if pc in ('c8b0','c968','cd5e'):
   assert post(r,'w4114')==0
   reset_hist[(pc,bool(prev(r,'w4114')))]+=1
   if prev(r,'w4114'):reset_rows.append(r)
  if pc=='cbca':
   sub=r;sub_after=None
  if pc=='cc2e':
   assert sub
   old=s(prev(sub,'w4114'));new=s(prev(r,'r26'));i=s(prev(sub,'w4112'))
   dr=s(prev(sub,'w44de')-sub['min_q'])
   x=s(dr)>>8
   z=i+x*(sub['gain']>>1)
   out_of_range=not -32768<=z<=32767
   adjusted=old+256 if z>32767 and old<s(sub['hi_lim']) else old-256 if z< -32768 and old>s(sub['lo_lim']) else old
   next_i=0 if out_of_range else z
   assert (adjusted,next_i)==(new,s(prev(r,'r24'))),(k,sub,r,adjusted,next_i)
   assert post(r,'w44de')==(prev(sub,'w44de')+old-new)&65535,(k,sub,r)
   sub_after=(r,new,next_i)
  if pc=='cc33':
   assert sub_after and s(post(r,'w4114'))==sub_after[1]
   step=s(post(r,'w4114'))-s(prev(r,'w4114'))
   delta[step]+=1
   if step:
    t,new,ni=sub_after
    phases.append(dict(cycle=r['cycle'],from_4114=s(prev(r,'w4114')),to_4114=new,old_4112=s(prev(sub,'w4112')),next_4112=ni,gain=sub['gain']>>1,q_before=prev(sub,'w44de'),q_after=post(t,'w44de'),cdr=r['cd'],d2=r['d2'],bd=r['bd'],w44ec=r['w44ec']))
  if pc=='cc38' and sub_after:
   assert s(post(r,'w4112'))==sub_after[2]
  if pc=='c6a5':
   x=s(prev(r,'w4114'));y=r['w44ea']-32768
   assert s(prev(r,'r1e'))==y and s(post(r,'r1e'))==s(x+y),(k,r)
   curr=(r,x,y)
  if pc=='c6b4':
   assert curr
   a,x,y=curr
   v=sat(x+y,-32768,32767)
   assert s(prev(r,'r1e'))==v
   assert post(r,'r20')==(v+prev(r,'w44de'))&65535
  if pc=='c6c9':
   assert curr
   a,x,y=curr
   q=sat(prev(r,'w44de')+sat(x+y,-32768,32767),0,65535)
   c=sat(prev(r,'w44de')+y,0,65535)
   assert q==prev(r,'r20')
   z=q*r['w44d4'];actual=post(r,'r1c')+(post(r,'r1e')<<16)
   assert actual==z,(k,a,r,q,z,actual)
   m,g,sh=norm(r['w44d4'],q,r['b464a'])
   cm,cg,_=norm(r['w44d4'],c,r['b464a'])
   latest=dict(build_cycle=r['cycle'],sign_4114=x,source_q=prev(r,'w44de'),centered_44ea=y,q_with=q,q_without=c,norm44e2=m,norm464e=g,counterfactual44e2=cm,counterfactual464e=cg,raw44D4=r['w44d4'],raw464a=r['b464a'])
   obs['q_changed']+=(q!=c)
   obs['factor_changed']+=((m,g)!=(cm,cg))
  if pc=='e40b':
   f=prev(r,'w44e2')
   base=prev(r,'r42')
   value=post(r,'r38')+(post(r,'r3a')<<16)
   assert value==f*base
   if latest:
    l=latest
    if (f,r['u464e'])!=(l['norm44e2'],l['norm464e']):
     zero_drift+=1
     if l['sign_4114']:raise ValueError((k,r,l))
    elif l['sign_4114']:
     obs['e40b_sourced_nonzero']+=1
     dct=l|dict(consume_cycle=r['cycle'],incoming_R42=base,multiply_actual=value,no_4114_product=base*l['counterfactual44e2'])
     obs['e40b_product_changed']+=(value!=dct['no_4114_product'])
     down.append(dct)
 if k=='b20':assert len(phases)>0 and len(down)>0
 if k=='control':assert not phases and not down
 for fn,rows in ((k+'.cc33_changes.csv',phases),(k+'.sample_44e2.csv',down),(k+'.resets.csv',reset_rows)):
  if not rows:continue
  with (e/fn).open('w') as f:
   w=csv.DictWriter(f,fieldnames=[*rows[0]]);w.writeheader();w.writerows(rows)
 oldname={'b20':'adc3-b20','control':'trial'}.get(k)
 identical={}
 if oldname:
  old=p.parent/'agent_411a_native'/oldname
  for x in d.iterdir():
   if x.name=='lifecycle.csv':continue
   if x.name=='watch.csv':continue # generation of predecessor differed in diagnostic watch fields only
   assert sha(x)==sha(old/x.name),(k,x)
   identical[x.name]=sha(x)
 (e/(k+'.summary.txt')).write_text(summary)
 result[k]=dict(clean=valid,counts=obs,updates={str(i):j for i,j in delta.items()},reset_hist={f'{x}/nonzero_{y}':n for (x,y),n in reset_hist.items()},first_update=(phases[0] if phases else None),last_update=(phases[-1] if phases else None),first_consumed=(down[0] if down else None),last_consumed=(down[-1] if down else None),branch_misalignment_without_activity=zero_drift,unchanged=identical,trace_sha=sha(d/'lifecycle.csv'))
(e/'report.json').write_text(json.dumps(result,indent=2)+'\n')
for k,r in result.items():print(k,r['updates'],r['counts']['e40b_sourced_nonzero'],r['counts']['e40b_product_changed'],r['reset_hist'])
