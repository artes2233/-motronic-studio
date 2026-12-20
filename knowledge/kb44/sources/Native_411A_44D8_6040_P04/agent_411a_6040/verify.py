from pathlib import Path
from hashlib import sha256
from collections import Counter
from bisect import bisect_left,bisect_right
import csv,json
p=Path(__file__).resolve().parent
o=p/'evidence';o.mkdir(exist_ok=True)
root=p.parent
def load(f,s=';'):
 return list(csv.DictReader(f.open(),delimiter=s))
def hx(f):return sha256(f.read_bytes()).hexdigest()
roms={'b25':'stock25/b25/7951.bin','cfaf':'temp_audit/7951.bin','control':'stock25/b25/7951.bin'}
report={}
for n,rom in roms.items():
 d=p/n
 original=root/'agent_411a_consume'/n
 names={x.name for x in original.iterdir()}-{'consumption.csv'}
 assert names=={x.name for x in d.iterdir()}-{'consumption.csv','corr6040.csv'}
 same={k:hx(d/k) for k in sorted(names)}
 assert same=={k:hx(original/k) for k in sorted(names)}
 assert hx(p/f'{n}.stdout')==hx(root/'agent_411a_consume'/f'{n}.stdout')
 assert all(x in (d/'summary.txt').read_text() for x in ('steps=117000000','ROM_check=PASS','software_resets=0','HSI_lost=0','collisions=0'))
 # The old trace included these PCs. Match all preserved operations, so the observer cannot change selection or publication.
 keep={'e4ff','e61d','e518'}
 trace=load(d/'consumption.csv');old_trace=load(original/'consumption.csv')
 assert [x for x in trace if x['pc'] not in keep]==old_trace
 bseries={k:[(int(x['cycle']),x) for x in trace if x['pc']==k] for k in keep|{'e4d5'}}
 btimes={k:[t for t,_ in v] for k,v in bseries.items()}
 app={int(x['publish_cycle']):x for x in load(root/'agent_411a_consume/evidence'/f'{n}.applications.csv',',')}
 assert all(int(x['w4118'])==0 for x in app.values())
 bus=load(d/'corr6040.csv')
 frame=load(d/'exchange.csv')
 frames=[x for x in frame if x['length']=='5']
 w=[(int(x['cycle']),x['pc'],int(x['byte'],16)) for x in bus if x['port']=='6040' and x['pc'] in ('e504','e509','e622','e627')]
 cmd=[(int(x['cycle']),x['pc'],int(x['byte'],16)) for x in bus if x['port']=='6040' and x['pc'] in ('e3fc','e401')]
 cmd_t=[q[0] for q in cmd]
 accum_times=[int(x['cycle']) for x in bus if x['port']=='6009']
 assert len(w)>=4*len(frames)
 timing=[[],[],[]]
 cuts=0;late_final_duplicate=0;cut_rows=[];res=[];summary=Counter();high_byte_change=0
 def between(k,l,r):
  times=btimes[k];i=bisect_right(times,l);j=bisect_left(times,r)
  return bseries[k][i:j]
 for i,row in enumerate(frames):
  seq=w[i*4:i*4+4]
  assert tuple(x[1] for x in seq)==('e504','e509','e622','e627')
  tl,tl2,th,th2=[x[0] for x in seq]
  low,low2,high,high2=[x[2] for x in seq]
  assert low==low2 and high==high2 and tl<tl2<th<th2
  ack=int(row['ack_cycle'])
  assert th<=ack and (i==0 or int(frames[i-1]['ack_cycle'])<tl)
  if th2>ack:
   late_final_duplicate+=1
   assert th2-ack<2048 and (i+1==len(frames) or th2<w[(i+1)*4][0])
  ci=bisect_left(cmd_t,tl)
  ct1,ct2=cmd[ci-2:ci]; assert ct1[1]=='e3fc' and ct2[1]=='e401' and ct1[2]==ct2[2]==int(row['command_hex'],16)
  assert ct2[0]<tl
  lobs=between('e4ff',ct2[0],tl)
  hobs=between('e61d',tl2,th)
  assert len(lobs)==len(hobs)==1,(n,i,lobs,hobs)
  lcy,lr=lobs[0];hcy,hr=hobs[0]
  assert int(lr['r38_after'])&255==low and int(hr['r42_after'])&255==high
  po=between('e4d5',ct2[0],lcy)
  assert len(po)==1,(n,i,po)
  pcy,pr=po[0]
  assert not between('e4d5',pcy,hcy)
  val=low+256*high
  assert val==int(pr['w44d8_after'])==int(row['ram44d8'])==int(row['word_le_raw'])
  assert bytes.fromhex(row['data_hex'])[2:]==bytes([ct1[2],low,high])
  timing[0].append(tl-pcy);timing[1].append(th-tl);timing[2].append(ack-pcy)
  cut=bool(ct1[2]&64)
  if cut:
   cuts+=1
   acc=between('e518',pcy,ack)
   row_cut={'command':f'{ct1[2]:02X}','publish_cycle':pcy,'ack':ack,'word':val,'acc_gate':acc,'port6009_during_same_ack_window':bisect_left(accum_times,ack)-bisect_right(accum_times,pcy),'raw411a':int(pr['w411a'])}
   assert len(acc)==1 and acc[0][1]['next']=='e591' and int(acc[0][1]['b6'])&8
   assert not row_cut['port6009_during_same_ack_window'] and not row_cut['raw411a']
   cut_rows.append(row_cut)
  if pcy in app:
   a=app.pop(pcy)
   assert val==int(a['actual']) and not cut
   effect=int(a['effect'])
   cf=int(a['counterfactual_without_411a'])
   assert val-cf==effect
   high_byte_change+=((val>>8)!=(cf>>8))
   summary[effect]+=1
   res.append([i,f'{ct1[2]:02X}',ct1[0],ct2[0],pcy,lcy,tl,tl2,hcy,th,th2,ack,a['w411a'],a['w4116'],a['w4118'],a['r42_in'],low,high,val,cf,effect,row['data_hex']])
 assert not app
 assert cuts==1
 assert len(frames) in (8140,8141)
 assert len(res)==(0 if n=='control' else 119)
 cols='index command mode1 mode2 publish read_low low1 low2 read_high high1 high2 ack raw411a raw4116 raw4118 base low high assembled counterfactual_without_411a effect frame'.split()
 with (o/f'{n}.matched.csv').open('w') as f:
  v=csv.writer(f);v.writerow(cols);v.writerows(res)
 rb=(root/rom).read_bytes()
 patt={0xe3fc:'c70140603a',0xe401:'c70140603a',0xe4ff:'b301d84438',0xe504:'c701406038',0xe509:'c701406038',0xe61d:'b301d94442',0xe622:'c701406042',0xe627:'c701406042'}
 for a,v in patt.items():assert rb[a-0x8000:a-0x8000+len(bytes.fromhex(v))].hex()==v,a
 report[n]={'frames':len(frames),'all_data_pair_writes':len(w),'all_command_writes':len(cmd),'same_artifacts':same,'same_stdout':hx(p/f'{n}.stdout'),'trace_before_filter_sha256':hx(d/'consumption.csv'),'bus_sha256':hx(d/'corr6040.csv'),'applied_steps':summary,'high_byte_change':high_byte_change,'unacked_suffix_writes':len(w)-4*len(frames),'cut_only':cut_rows,'late_final_duplicate':late_final_duplicate,'timing_ranges':[(min(x),max(x)) for x in timing],'rom_opcodes':{f'{a:04x}':v for a,v in patt.items()}}
 (o/f'{n}.summary.txt').write_bytes((d/'summary.txt').read_bytes())
(o/'report.json').write_text(json.dumps(report,indent=2)+'\n')
for n,r in report.items():print(n,r['frames'],r['applied_steps'],r['high_byte_change'],r['cut_only'])
