from pathlib import Path
import csv, collections, hashlib,json
p=Path(__file__).resolve().parent
root=p.parent
out={}
for tag in ('b20','b25','cfaf'):
 d=p/tag; ref=root/'coord49'/(tag+'_full'); count=collections.Counter(); errors=[]; full=None; samples=[]; ks=collections.Counter(); ss=collections.Counter()
 def chk(ok,r,msg):
  if not ok:errors.append((r['cycle'],r['pc'],msg))
 for r in csv.DictReader((d/'fuel51.csv').open(),delimiter=';'):
  r={k:v if k in ('pc','next') else int(v) for k,v in r.items()};pc=r['pc']; nxt=r['next']; val=r['r38']+(r['r3a']<<16); after=r['r38a']+(r['r3aa']<<16); count[pc]+=1
  if nxt=='8015':
   count['irq_deferrals']+=1;continue
  if pc=='e40b' and nxt=='e411':
   chk(after==r['r42']*r['k'],r,'MULU'); full=(r['cycle'],r['r42'],r['k'],r['s']);ks[r['k']]+=1;ss[(256-r['s'])&31]+=1
  if pc=='e411' and nxt=='e416':chk(r['r3ca']==r['s'],r,'LDB')
  if pc=='e416' and nxt=='e418':chk(r['r3ca']==(-r['r3c'])%256,r,'NEGB')
  if pc=='e418' and nxt=='e41b':chk(after==val>>(r['r3c']&31),r,'SHRL')
  if pc=='e41e':chk(nxt==('e427' if r['r3a']==0 else 'e420'),r,'JE')
  if pc=='e420':chk(r['r42a']==65535,r,'saturation')
  if pc=='e427':chk(nxt=='e42a',r,'ST exit');chk(r['r42a']==r['r38'],r,'ST')
  if pc in ('e427','e424') and full is not None:
   cy,x,k,s=full; result=min(65535,(x*k)>>((-s)&31));chk(r['r42a']==result,r,'chain');samples.append((cy,x,k,s,(-s)&31,result,r['r42a'],pc));full=None
 with (p/(tag+'.verified.csv')).open('w') as f:
  w=csv.writer(f);w.writerow(['cycle','r42_in','word44e2','byte464e','shift','expected','actual','exit_pc']);w.writerows(samples)
 assert len(samples)==count['e40b']-sum(1 for r in csv.DictReader((d/'fuel51.csv').open(),delimiter=';') if r['pc']=='e40b' and r['next']=='8015')
 files=sorted(f.name for f in ref.iterdir()); mismatches=[f for f in files if not (d/f).exists() or (d/f).read_bytes()!=(ref/f).read_bytes()];
 boundary=list(csv.DictReader((p/(tag+'.boundary.csv')).open()))[0];out[tag]={'instructions':dict(count),'chains':len(samples),'k_histogram':dict(ks),'shift_histogram':dict(ss),'baseline_files':len(files),'baseline_mismatches':mismatches,'errors':errors,'boundary':boundary}
 print(tag,'chains',len(samples),'shifts',ss,'k distinct',len(ks),'matches',len(files)-len(mismatches),'/',len(files),'errors',len(errors),errors[:4])
(p/'report.json').write_text(json.dumps(out,indent=2)); assert all(not x['errors'] and not x['baseline_mismatches'] and int(x['boundary']['errors'])==0 for x in out.values())
