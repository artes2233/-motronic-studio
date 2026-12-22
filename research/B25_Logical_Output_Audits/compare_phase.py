"""Place qualified virtual Timer1 HSO0 falls relative to ideal nominal slot 1."""
from bisect import bisect_right
from collections import Counter
import argparse
import json
from pathlib import Path

UNIT=1<<20
HZ=12000000
STEP=480000
TARGETS=(840000,1800000)

def check(ok,why):
 if not ok:raise ValueError(why)
def tags(lines,baseline):
 normal=[];markers=[];edges=[];samples=[];end=steps=nh=0;off=False;pending=[]
 for raw in lines:
  f=raw.split();check(f and not off,'record after OFF or empty')
  if f[0]=='P':
   check(len(f)==6,'P width')
   actual,ideal,half,rev,slot=map(int,f[1:])
   check(0<=actual and 0<half<1<<60 and 0<=rev and 1<=slot<=120,'P bounds')
   check(0<=actual*UNIT-ideal<half,'phase delivery unqualified')
   check(not markers or ideal>markers[-1][0],'P not ordered')
   markers.append((ideal,half,rev,slot,actual,len(samples)));pending.append(actual)
  elif f[:2]==['I','H']:
   check(len(f)==7,'I H width')
   t,timer,target,old,new=map(int,f[2:])
   check(timer in (1,2) and 0<=target<=65535 and (old,new) in ((1,0),(0,1)),'not a logical transition')
   check(not edges or t>=edges[-1][0],'I H out of order')
   edges.append((t,timer,old,new,len(samples),target));pending.append(t)
  elif f[:2] in (['I','L'],['I','F']):
   if f[1]=='L':
    check(len(f)==5,'I L width');t,old,new=map(int,f[2:])
    check(all(0<=x<=255 for x in (old,new)),'invalid latch')
   else:
    check(len(f)==11,'I F width');t,due,latch,seq,*b=map(int,f[2:])
    check(0<=latch and latch+32==due<=t and seq>0 and all(0<=x<=255 for x in b),'invalid acceptance')
   pending.append(t)
  else:
   normal.append(raw)
   if f[0]=='H':check(len(f)==7,'H width');nh+=1
   elif f[0]=='S':
    check(len(f)==15,'S width')
    ix,start,stop,s,rpm,count,cd,_d2,_d4,ae,*_=map(int,f[1:])
    check(ix==len(samples) and start==end and start<stop and s>steps and nh==count and (ix+1)*STEP<=stop<(ix+1)*STEP+200 and 0<=rpm<=6800000 and 0<=cd<=255 and 0<=ae<=255,'S identity')
    check(all(start<=v<=stop for v in pending),'observation outside S')
    samples.append((rpm,cd,ae));end=stop;steps=s;pending=[];nh=0
   elif f[0]=='OFF':
    check(f==['OFF',str(len(samples)),str(end)] and len(samples)>0 and not pending and not nh,'OFF mismatch');off=True
   else:raise ValueError('unsupported output')
 check(off and normal==baseline,'instrumentation changed original S/H/OFF')
 return markers,edges,samples

def analyze(markers,edges,samples):
 times=[m[0] for m in markers];counts={s:[Counter(),Counter(),Counter(),0] for s in TARGETS}
 for t,timer,old,new,ix,target in edges:
  rpm,cd,ae=samples[ix]
  if (timer,old,new)!=(1,1,0) or rpm not in counts:continue
  stat,mod,cds,_=counts[rpm];i=bisect_right(times,t*UNIT)-1
  if i<0 or i+1>=len(markers) or ix<3 or any(samples[j][0]!=rpm for j in range(ix-3,min(ix+2,len(samples)))):
   counts[rpm][3]+=1;continue
  left,half,rev,slot,_actual,lw=markers[i]
  right,rhalf,nrev,nslot,_nactual,rw=markers[i+1]
  expected=(HZ*500*UNIT+rpm//2)//rpm
  if right-left!=half or half!=rhalf or half!=expected or (nrev,nslot)!=((rev,slot+1) if slot<120 else (rev+1,1)) or samples[lw][0]!=rpm or samples[rw][0]!=rpm:
   counts[rpm][3]+=1;continue
  phase_mdeg=3000*(slot-1)+3000*(t*UNIT-left)//half
  stat[phase_mdeg//1000]+=1;mod[phase_mdeg%60000//1000]+=1;cds[40*cd]+=1
 return {rpm//1000:{'virtual_slot1_zero_degree_bins':dict(sorted(a.items())),'modulo_60_degree_bins':dict(sorted(b.items())),'guest_cd_rpm':dict(sorted(c.items())),'associated_timer1_falls':sum(a.values()),'unqualified_timer1_falls':d} for rpm,(a,b,c,d) in counts.items()}

def read(path):
 return [x.decode('ascii') for x in path.read_bytes().splitlines(keepends=True)]
def main():
 p=argparse.ArgumentParser(description=__doc__)
 p.add_argument('trace',type=Path);p.add_argument('baseline',type=Path);p.add_argument('--known-tape',action='store_true')
 a=p.parse_args()
 m,e,s=tags(read(a.trace),read(a.baseline))
 result=dict(scope='IDEAL_VIRTUAL_CRANK_COORDINATE_NOT_TDC_OR_SPARK',baseline_exact=True,windows=len(s),markers=len(m),result=analyze(m,e,s))
 if a.known_tape:
  check(len(s)==1178 and len(m)==86639,'not exact expected actuation tape')
  result['stationary_slices']={}
  for rpm,low,high in ((840,297,396),(1800,857,956)):
   check(all(s[ix][0]==rpm*1000 for ix in range(low,high+1)),'different stationary input')
   row=analyze(m,[v for v in e if low<=v[4]<=high],s)[rpm]
   result['stationary_slices'][rpm]=dict(low_slot=low,high_slot=high,**row)
 print(json.dumps(result,indent=2))
if __name__=='__main__':main()
