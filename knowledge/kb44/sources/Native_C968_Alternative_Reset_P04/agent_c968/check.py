from pathlib import Path
from collections import Counter
from hashlib import sha256
import csv,json
p=Path(__file__).resolve().parent
o=p/'evidence';o.mkdir(exist_ok=True)
def signed(x):return (x+32768)%65536-32768
kinds={'sweep':'b20','load-sweep':'b25','c968-b20':'b20','c968-b25':'b25','extend-b25':'b25','admitted-b20':'b20','admitted-b25':'b25'}
evidence={}
for tag,k in kinds.items():
 d=p/tag
 if not (d/'summary.txt').exists() or not (d/'summary.txt').stat().st_size:continue
 rf=p.parent/'stock25'/k/'7951.bin';b=rf.read_bytes()
 a5=b[0xeac5-32768];a6=b[0xeac6-32768]
 t=b[0xebe6-32768];hi=b[0xebee-32768];counter=b[0xebea-32768]
 assert hi==100 and counter==250 and b[0xfe57-32768]==128
 cnt=Counter(); mx=qmax=0;first_after=None;prior_mul=None;post_mul=[];state=None;decs=[];claims=[];strong=[];recent_first=None;trigger=None
 for vals in csv.DictReader((d/'c968.csv').open(),delimiter=';'):
  r={j:(v if j in ('pc','next') else int(v)) for j,v in vals.items()};pc=r['pc']
  cnt[pc]+=1
  if pc=='93ba':recent_first=r
  if pc=='93d0':
   mx=max(mx,r['46ce']);cnt['above_100']+=r['46ce']>100
   if recent_first and r['cycle']-recent_first['cycle']<1000:
    initial=recent_first['r53']
    scaled=initial*t//r['cd'] if r['cd']>t else initial
    assert (recent_first['r27']+scaled)&255==r['46ce'],(tag,r,recent_first)
    cnt['verified_46ce_math']+=1
   recent_first=None
  if pc=='c922':
   assert a6<=2*(r['adc6']//2)<=a5
   state=r;cnt['at_c922_above100']+=r['46ce']>100
   qmax=max(qmax,r['46ce'])
  if pc=='c93e':
   assert state and not state['r23']&1 and state['b7']&64 and state['46ce']>100
   assert r['4534']==r['prev4534']-1
   if not decs or r['prev4534']!=decs[-1]['4534']:decs=[]
   decs.append(r)
  if pc=='c968':
   assert state and not state['r23']&1 and state['b7']&64 and state['46ce']>100
   assert len(decs)==250 and decs[-1]['4534']==0
   assert r['4114']==0 and r['prev4534']==0
   assert all(r[j]==state[j] for j in ('4112','410e','4110','411a'))
   claims.append(r)
   strong.extend(decs+[r])
   decs=[]
   trigger=r
  if pc=='e40b':
   if trigger and len(post_mul)<4:post_mul.append(r)
   prior_mul=r
 s=(d/'summary.txt').read_text()
 assert 'ROM_check=PASS' in s
 if strong:
  with (o/(tag+'.counter_and_clear.csv')).open('w') as f:
   w=csv.DictWriter(f,fieldnames=strong[0]);w.writeheader();w.writerows(strong)
 (o/(tag+'.summary.txt')).write_text(s)
 evidence[tag]={'ROM':k,'limits':[a6,a5,hi],'stock_4534_reload_value':counter,'max46ce':mx,'max_46ce_inside_c922':qmax,'counts':dict(cnt),'clean':all(x in s for x in ('software_resets=0','HSI_lost=0','wd=0')),'remaining_streak_without_reset':len(decs),'clear_events':claims,'post_clear_mul':post_mul,'trace_sha':sha256((d/'c968.csv').read_bytes()).hexdigest()}
for label,cycle,prior in [('admitted-b20',1186912280,-1280),('admitted-b25',1832194014,-1024)]:
 if label not in evidence:continue
 t=evidence[label]
 assert t['clean'] and t['counts']['c93e']==250 and len(t['clear_events'])==1
 rr=t['clear_events'][0]
 assert rr['cycle']==cycle and signed(rr['prev4114'])==prior and rr['4114']==0
for label in ('c968-b20','extend-b25'):
 if label in evidence:assert not evidence[label]['clear_events'] and evidence[label]['counts'].get('c922',0)==0
(o/'report.json').write_text(json.dumps(evidence,indent=2)+'\n')
for k,r in evidence.items():print(k,r['max46ce'],r['max_46ce_inside_c922'],r['counts'].get('c93e',0),r['clean'],[(a['cycle'],signed(a['prev4114'])) for a in r['clear_events']])
