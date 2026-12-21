"""Audit standalone stock B25 output events without changing guest state."""
import argparse
from collections import Counter
from hashlib import sha256
import json
from pathlib import Path
import subprocess

PINS = {
 '7951.bin':'57302f5be00760fae50a1a4e033a19ba7206b0709201f44d5e21f086f4536822',
 'mask.bin':'5923ed1baf97bf52dcd9b01f62e9414239412af846ad310ae63c539a473e61b8',
 'normal_dme31.json':'fdfaf316ae5ef8a31e0e59ce77fb63403aed41e9385a45f83698edb91124cf60',
 'stand_zero.boot.csv':'416c503e269afee9b76a0995add82b8be6dce378fbaf6ba2fc8c5375ad69eb83',
}
STAGES = [
 ('OFF',48,0,100,126),('CRANK_160',30,160,100,126),('CRANK_270',60,270,100,126),
 ('WARM_840',260,840,100,126),('FORCED_DROOP_650',120,650,100,126),('RETURN_840',220,840,100,126),
 ('ONE_THROTTLE_STEP',220,1800,315,520),('RELEASE',220,840,100,126),
]
def need(ok, why):
 if not ok:raise ValueError(why)
def read_run(exe,assets,tape):
 p=subprocess.run([str(exe),'stand_zero.boot.csv'],cwd=assets,input=tape,text=True,capture_output=True,timeout=170)
 need(p.returncode==0 and not p.stderr,('worker status',p.returncode,p.stderr[-400:]))
 return p.stdout.splitlines()
def summarize(lines,stages,*,iac=False):
 normal=[]; idx=0; end=0; seen_off=False; fuel_seq=0; last_latch=255
 last_tick={}; jp=None; j2=None; pending=[]; return_levels=None
 summary={k:{'windows':0,'hso0':Counter(),'latch_writes':0,'receiver_frames':0,
            'fuel_word_min_max':None,'cd_rpm_min_max':None,
            'iac': [{'cam_rises':0,'cam_falls':0,'direct_rises':0,'direct_falls':0,'high_ticks':0}
                    for _ in range(2)] if iac else None,'observed_ticks':0} for k,*_ in STAGES}
 def minmax(s,key,v):
  r=s[key]
  s[key]=[v,v] if r is None else [min(v,r[0]),max(v,r[1])]
 for line in lines:
  a=line.split()
  need(not seen_off, 'records after OFF')
  if a[0]=='I':
   need(idx<len(stages) and len(a)>=3,'I after all input')
   k=a[1];t,*v=map(int,a[2:]);r=summary[stages[idx][0]]
   need(t>=end and t<(idx+1)*480000+200 and t>=last_tick.get(k,0),('foreign I event',idx,t,k))
   last_tick[k]=t
   pending.append((k,t,v))
   if k=='F':
    ack,latch,seq,b0,b1,b2,b3,b4=v
    need(seq==fuel_seq+1 and latch+32==ack<=t and all(0<=b<=255 for b in (b0,b1,b2,b3,b4)),'not a completed 6040 frame')
    fuel_seq=seq;r['receiver_frames']+=1
    minmax(r,'fuel_word_min_max',b3+b4*256)
   elif k=='L':
    old,new=v
    need(old==last_latch and 0<=new<=255,'6041 write gap or invalid byte')
    last_latch=new;r['latch_writes']+=1
   elif k=='H':
    timer,target,old,new=v
    need(timer in (1,2) and 0<=target<=65535 and (old,new) in ((0,1),(1,0)),'not a CAM edge')
    r['hso0'][f'T{timer}_{old}_to_{new}']+=1
   else:raise ValueError(('unknown I type',k))
  elif a[0]=='J1':
   need(iac and jp is None,'unexpected or duplicate J1')
   jp=list(map(int,a[1:]))
  elif a[0]=='J2':
   need(j2 is None,'duplicate J2')
   j2=list(map(int,a[1:]))
  else:
   normal.append(line)
   if a[0]=='H':continue
   if a[0]=='OFF':
    need(a==['OFF',str(len(stages)),str(end)] and idx==len(stages) and jp is None and j2 is None and not pending,'invalid OFF')
    seen_off=True
    continue
   need(a[0]=='S' and len(a)==15 and idx<len(stages),'invalid standard window')
   slot,lo,hi,_steps,echo,_hits,cd,*_=map(int,a[1:])
   stage,rpm=stages[idx]; r=summary[stage]
   need(slot==idx and echo==rpm*1000 and lo==end and hi>lo,'unmatched standard window')
   r['windows']+=1;r['observed_ticks']+=hi-lo
   minmax(r,'cd_rpm_min_max',40*cd)
   if iac:
    need(j2 is not None and len(j2)==20 and j2[:3]==[idx,lo,hi],'J2 must follow matching slot')
    need(all(lo<=event[1]<=hi for event in pending),'logic event outside actual window')
    f=[(t,v) for k,t,v in pending if k=='F']
    l=[(t,v) for k,t,v in pending if k=='L']
    h=[(t,v) for k,t,v in pending if k=='H']
    ff=list(f[-1][:1])+f[-1][1][:2]+f[-1][1][3:] if f else [0]*8
    ll=[l[-1][0],l[-1][1][1]] if l else [0,0]
    hh=[h[-1][0],h[-1][1][0],h[-1][1][3]] if h else [0,0,0]
    hz=[sum(v[3]==i for _,v in h) for i in (1,0)]
    expected=[len(f)]+ff+[len(l)]+ll+hz+hh
    need(j2[3:]==expected,('J2 is not raw observer aggregate',idx,expected,j2[3:]))
    need(jp is not None and jp[:3]==[idx,lo,hi] and len(jp)==17,'J1 must follow matching slot')
    current_levels=[jp[3],jp[10]]
    need(return_levels is None or return_levels==current_levels,'IAC initial level discontinuity')
    return_levels=[jp[4],jp[11]]
    for ci,data in enumerate((jp[3:10],jp[10:17])):
     initial,final,high,cr,cf,dr,df=data
     need(initial in (0,1) and final in (0,1) and 0<=high<=hi-lo and min(cr,cf,dr,df)>=0 and cr+dr-cf-df==final-initial,'invalid channel occupancy')
     for key,val in zip(('high_ticks','cam_rises','cam_falls','direct_rises','direct_falls'),(high,cr,cf,dr,df)):
      r['iac'][ci][key]+=val
   jp=None;j2=None;pending.clear()
   idx+=1;end=hi
 need(seen_off,'no clean terminal record')
 for row in summary.values():
  if iac:
   for ch in row['iac']:ch['high_fraction']=ch['high_ticks']/row['observed_ticks']
 return normal,{'scope':'EXACT_STOCK_VIRTUAL_IO_ONLY','model_seconds':end/12000000,'windows':idx,'clean_off':seen_off,'stages':summary}
def main():
 ap=argparse.ArgumentParser(description=__doc__)
 for k in ('baseline','observer','assets'):ap.add_argument(k,type=Path)
 ap.add_argument('--iac',action='store_true')
 a=ap.parse_args()
 base,obs,root=(getattr(a,k).resolve(strict=True) for k in ('baseline','observer','assets'))
 def pins():
  for name,sha in PINS.items():need(sha256((root/name).read_bytes()).hexdigest()==sha,name)
 pins()
 ntc=json.loads((root/'normal_dme31.json').read_bytes())['ntc']
 def temp(t):return min(range(1024),key=lambda i:abs(ntc[i]-t))
 stages=[];words=[]
 for label,n,rpm,tps,maf in STAGES:
  stages.extend([(label,rpm)]*n)
  words.extend([f'1 {rpm*1000} {maf} {tps} 811 360 {temp(20)} {temp(82)}\n']*n)
 tape=''.join(words)+'0 0 0 0 0 0 0 0\n'
 ref=read_run(base,root,tape)
 raw=read_run(obs,root,tape)
 normal,r=summarize(raw,stages,iac=a.iac)
 need(ref==normal,'passive observation perturbed accepted outputs')
 pins()
 r['baseline_h_s_off_identical']=True
 r['j1_j2_match_native_window_and_raw_events']=a.iac
 r['baseline_stdout_sha256']=sha256(('\n'.join(ref)+'\n').encode()).hexdigest()
 r['observed_modes']={k:any(row[k] for row in r['stages'].values()) for k in ('receiver_frames','latch_writes','hso0')}
 if a.iac:r['observed_modes']['hso2_and_3_cam_transitions']=all(any(row['iac'][i]['cam_rises']>0 and row['iac'][i]['cam_falls']>0 for row in r['stages'].values()) for i in range(2))
 print(json.dumps(r,indent=2))
if __name__=='__main__':main()
