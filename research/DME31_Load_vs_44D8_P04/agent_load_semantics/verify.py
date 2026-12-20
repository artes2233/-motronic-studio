from pathlib import Path
from hashlib import sha256
from zipfile import ZipFile
from bisect import bisect_left,bisect_right
from collections import Counter,defaultdict
import csv,json,io
p=Path(__file__).resolve().parent
root=p.parent
o=p/'evidence';o.mkdir(exist_ok=True)
def h(f):return sha256(f.read_bytes()).hexdigest()
source={}
for tag,addr,expected_off in [('DME31','0x00D2',0xa059),('DME31_R','0x00D5',0x8ea3)]:
 f=root/'diolum_dme31'/f'{tag}.prg'
 raw=bytes(x^0xf7 for x in f.read_bytes())
 key=('Lastsignal\0RAM\0'+addr+'\0--\x001\x000.05\x000\x00ms\x00').encode()
 offset=raw.index(key)
 assert offset+key.index(b'0.05')==expected_off
 source[tag]={'sha':h(f),'row_offset':hex(offset),'factor_offset':hex(expected_off),'fields':key.decode().split('\0')[:-1], 'matrix_job_pattern_count':raw.count(b'Lastsignal')}
old=root/'Motronic_405_Load_to_F0FC_v1.zip'
z=ZipFile(old); assert z.testzip() is None
def mix(a,b,a0,a1,x):
 return a+((abs(b-a)*(x-a0))//(a1-a0))*(1 if b>=a else -1) if a0!=a1 else a
def unpack_ax(z):
 n=z[1];d=z[2:2+n];a=256-sum(d);nodes=[a]
 for i in d[:-1]:
  a+=i;nodes.append(a)
 return nodes,z[n+2:]
def span(ax,x):
 j=bisect_right(ax,x)
 if j==0:return 0,0
 if j==len(ax):return j-1,j-1
 return j-1,j
def f0fc(rom,x,y):
 a,q=unpack_ax(rom[0x70fc:]);b,body=unpack_ax(q)
 i,k=span(a,x);j,l=span(b,y)
 def inrow(z):
  u,v=[body[z*len(b)+q]*256 for q in (j,l)]
  return mix(u,v,b[j],b[l],y)
 return mix(inrow(i),inrow(k),a[i],a[k],x)
rep={'diolum':source,'codex_zip_hash':h(old),'vm':{}}
for k,romf in [('b20','stock25/b20/7951.bin'),('b25','stock25/b25/7951.bin'),('cfaf','temp_audit/7951.bin')]:
 d=p/k; rom=(root/romf).read_bytes(); ref=root/'coord49'/f'{k}_full'
 rest={x.name for x in d.iterdir()}-{'load_observe.csv'}
 assert rest=={x.name for x in ref.iterdir()}
 assert all(h(d/q)==h(ref/q) for q in rest)
 oldcalls={int(r['cycle']):r for r in csv.DictReader(io.StringIO(z.read(k+'.calls.csv').decode()))}
 trace=[{a:(b if a in ('pc','next') else int(b)) for a,b in r.items()} for r in csv.DictReader((d/'load_observe.csv').open(),delimiter=';')]
 frames=[a for a in csv.DictReader((d/'exchange.csv').open(),delimiter=';') if a['length']=='5']
 pubs=[]; cnt=Counter(); hist=defaultdict(list); strong=defaultdict(list); prior_mul=None
 last_filter=None; lastcall=None; time_D2=None
 for r in trace:
  inst=r['pc'];cnt[inst]+=1
  if inst=='e294':
   last_filter=256*r['ce_before']+r['rem_before']+(r['d0_before']-r['ce_before'])*r['weight']
  if inst=='e2e8':
   assert divmod(last_filter,256)==(r['ce_after'],r['rem_after'])
   last_filter=None
  if inst=='beb9':
   assert (r['ce_before']//50)&255==r['post_d2'];time_D2=r['cycle']
  if inst=='bec4':assert (r['d0_before']//50)&255==r['post_d3']
  if inst=='9a52':
   assert r['b6']&3==0
   lastcall=r|{'d2_update_cycle':time_D2}
  if inst=='9a55':
   c=lastcall; a=oldcalls.pop(c['cycle'])
   x=c['post_d2']; y=c['post_d3']; cd=c['post_cd']
   new=f0fc(rom,cd,x)
   assert new==r['r48']==int(a['R48'])
   assert int(a['D2'])==x and int(a['D3'])==y and int(a['R1E'])==c['r1e']
   assert c['r1e']*new==r['r1e']*65536+r['r1c']==int(a['product'])
   cnt['wrong_d3']+=f0fc(rom,cd,y)!=new
   lastcall=None
  if inst=='e40b':prior_mul=r
  if inst=='e4d5':
   assert prior_mul
   pubs.append(r|{'last_d2_update':time_D2,'e40b_cycle':prior_mul['cycle'],'e40b_incoming_r42':prior_mul['src_r42']})
 assert not oldcalls and lastcall is None
 times=[r['cycle'] for r in pubs]
 pairs=[]
 for fr in frames:
  ack=int(fr['ack_cycle']);ix=bisect_left(times,ack)-1
  r=pubs[ix]
  assert int(fr['word_le_raw'])==r['w44d8']==r['r42_after']==int(fr['ram44d8'])
  assert ack-r['cycle']<20000
  mode=int(fr['command_hex'],16)
  record={'d2':r['post_d2'],'d3':r['post_d3'],'cd':r['post_cd'],'b6':r['b6'],'cut':bool(mode&64),'ce':r['ce_after'],'d0':r['d0_after'],'e4d5':r['cycle'],'ack':ack,'w44d8':r['w44d8'],'frame':fr['data_hex'],'e40b_cycle':r['e40b_cycle'],'e40b_incoming_r42':r['e40b_incoming_r42'],'mant44e2':r['44e2'],'exp464e':r['464e'],'diag_ms_hundredths':5*r['post_d2']}
  pairs.append(record)
  if not mode&64:
   hist[tuple(record[x] for x in ('d2','d3','cd','b6'))].append(record)
   strong[tuple(record[x] for x in ('d2','d3','cd','b6','ce','d0','mant44e2','exp464e'))].append(record)
 forks=sorted([(min(v,key=lambda x:x['w44d8']),max(v,key=lambda x:x['w44d8'])) for _,v in hist.items()],key=lambda a:a[1]['w44d8']-a[0]['w44d8'],reverse=True)
 assert forks[0][0]['w44d8']!=forks[0][1]['w44d8']
 exact=sorted([(min(v,key=lambda x:x['w44d8']),max(v,key=lambda x:x['w44d8'])) for _,v in strong.items()],key=lambda a:a[1]['w44d8']-a[0]['w44d8'],reverse=True)
 assert exact[0][0]['w44d8']!=exact[0][1]['w44d8']
 assert exact[0][0]['e40b_incoming_r42']!=exact[0][1]['e40b_incoming_r42']
 with (o/f'{k}.publications_and_frames.csv').open('w') as f:
  w=csv.DictWriter(f,fieldnames=pairs[0]);w.writeheader();w.writerows(pairs)
 rep['vm'][k]={'counts':cnt,'baseline_hash_matches':len(rest),'frames_matched':len(pairs),'same_D2_D3_CD_B6_unset_cut_witness':forks[0],'include_exact_ce_d0_and_effective_factor_witness':exact[0]}
(o/'report.json').write_text(json.dumps(rep,indent=2)+'\n')
for k,r in rep['vm'].items():print(k,r['frames_matched'],r['counts']['wrong_d3'],r['same_D2_D3_CD_B6_unset_cut_witness'])
print(source)
