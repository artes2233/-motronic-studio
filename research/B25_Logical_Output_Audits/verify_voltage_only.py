"""Isolated ADC3 A/B/A: verify raw lag and 6040 transport without any physical conversion."""
import argparse
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from hashlib import sha256
import json
from pathlib import Path
import re
import subprocess

PINS={
 '7951.bin':'57302f5be00760fae50a1a4e033a19ba7206b0709201f44d5e21f086f4536822',
 'mask.bin':'5923ed1baf97bf52dcd9b01f62e9414239412af846ad310ae63c539a473e61b8',
 'normal_dme31.json':'fdfaf316ae5ef8a31e0e59ce77fb63403aed41e9385a45f83698edb91124cf60',
 'stand_zero.boot.csv':'416c503e269afee9b76a0995add82b8be6dce378fbaf6ba2fc8c5375ad69eb83',
}
def need(ok,why):
 if not ok:raise ValueError(why)
def run(exe,root,tape):
 p=subprocess.run([str(exe),'stand_zero.boot.csv'],cwd=root,input=tape.encode('ascii'),capture_output=True,timeout=150)
 need(p.returncode==0 and not p.stderr,('worker',p.returncode,p.stderr[-300:]))
 return p.stdout
def verify(raw,plan,rom,ranges):
 summaries={label:{'d5':Counter(),'lag4649':Counter(),'fuel44d8':Counter(),'rx6040Fuel':Counter(),'rx6040Lag':Counter(),'ef6aWindows':0} for label in ('A1','B','A2')}
 curves={}; end=0; steps=0; slot=0; off=False; acked=0; pending=None; trows={}; qrows={}; hits={}
 total={'e22d_joined_any_r76':0,'e22d_joined_r76_2':0,'r76_2_same_snapshot_lag':0,'r76_2_not_same_snapshot_lag':0,'joined_4649_operand_read':0,'unmatched_4649_operand_read':0,'virtual_6040_frames':0}
 for line in raw.splitlines():
  a=line.split()
  need(bool(a) and not off,'record after OFF')
  k=a[0]
  if k==b'OFF':
   need(a==[b'OFF',str(len(plan)).encode(),str(end).encode()] and slot==len(plan) and pending is None and not hits,'OFF')
   off=True;continue
  need(slot<len(plan),'record beyond tape')
  label,rpm,_,_,_ = plan[slot]
  tail=label in summaries and slot>=curves.get(label,slot)+240
  curves.setdefault(label,slot)
  r=summaries.get(label)
  if k==b'T':
   t,seq,selector,raw2,lag,d5=map(int,a[1:])
   need(seq==acked+1 and seq not in trows and end<=t<(slot+1)*480000+200 and all(0<=b<=255 for b in (selector,raw2,lag,d5)),'observed second byte out of scope')
   trows[seq]=(t,selector,raw2,lag,d5)
  elif k==b'Q':
   t,seq,pc,rawq=map(int,a[1:])
   need(seq==acked+1 and 0xe1ff<=pc<=0xe22d and 0<=rawq<=255,'invalid 4649 operand read')
   qrows.setdefault(seq,[]).append((t,rawq))
  elif k==b'I':
   kind=a[1]
   need(kind in (b'F',b'L',b'H'),'unknown passive event')
   if kind==b'F':
    t,ack,latch,seq,*bs=map(int,a[2:])
    need(seq==acked+1 and latch+32==ack<=t and end<=t<(slot+1)*480000+200 and len(bs)==5 and all(0<=b<=255 for b in bs),'bad virtual frame')
    total['virtual_6040_frames']+=1;acked=seq
    q=trows.pop(seq,None)
    reads=qrows.pop(seq,[])
    if q:
     tot,sel,raw2,lag,d5=q
     need(tot<=latch and raw2==bs[1],'crossed receiver byte')
     total['e22d_joined_any_r76']+=1
     if sel==2:
      total['e22d_joined_r76_2']+=1
      key='r76_2_same_snapshot_lag' if lag==raw2 else 'r76_2_not_same_snapshot_lag'
      total[key]+=1
     matches=[(tr,v) for tr,v in reads if tr<=tot and v==raw2 and tot-tr<1000]
     if len(matches)==1:
      total['joined_4649_operand_read']+=1
      if tail:r['rx6040Lag'][str(raw2)]+=1
     elif reads:total['unmatched_4649_operand_read']+=1
    elif reads:total['unmatched_4649_operand_read']+=1
    if tail:r['rx6040Fuel'][str(bs[3]+256*bs[4])]+=1
  elif k==b'V':
   ix,hi,d5,lag,ti=map(int,a[1:])
   need(pending is None and ix==slot and 0<=d5<=255 and 0<=lag<=255 and 0<=ti<=65535,'bad voltage snapshot')
   pending=(hi,d5,lag,ti)
  elif k==b'H':
   mid,count,tick,pc,adr,b=map(int,a[1:])
   need(1<=mid<=99 and mid not in hits and 0<count<=360000 and 0<=pc<=65535,'map record')
   lo,hi=ranges[mid-1]
   need(lo<=adr<hi and rom[adr-32768]==b,'map RAW')
   hits[mid]=tick
  elif k==b'S':
   ix,lo,hi,ns,echo,count,*ram=map(int,a[1:])
   need(ix==slot and lo==end and (slot+1)*480000<=hi<(slot+1)*480000+200 and ns>steps
        and echo==rpm*1000 and len(ram)==8 and all(0<=b<=255 for b in ram) and count==len(hits)
        and all(lo<=tick<hi for tick in hits.values()) and pending and pending[0]==hi
        and pending[3]==ram[4]+256*ram[5],'bad stock S/V join')
   if tail:
    _,d5,lag,ti=pending
    r['d5'][str(d5)]+=1;r['lag4649'][str(lag)]+=1;r['fuel44d8'][str(ti)]+=1
    if 9 in hits:r['ef6aWindows']+=1
   end=hi;steps=ns;slot+=1;pending=None;hits.clear()
  else:raise ValueError(('unknown record',k))
 need(off,'missing terminal')
 return {'windows':slot,'modelSeconds':end/12000000,'cleanOff':off,**total,'segments':summaries}
def main():
 p=argparse.ArgumentParser(description=__doc__)
 for k in ('baseline','observer','assets','ranges'):p.add_argument(k,type=Path)
 a=p.parse_args()
 def pins():
  for k,h in PINS.items():need(sha256((a.assets/k).read_bytes()).hexdigest()==h,k)
 pins()
 rom=(a.assets/'7951.bin').read_bytes()
 ranges=[tuple(int(x,16) for x in r) for r in re.findall(r'{0x([0-9A-F]{4}),0x([0-9A-F]{4})}',a.ranges.read_text())]
 need(len(ranges)==99,'ranges')
 ntc=json.loads((a.assets/'normal_dme31.json').read_bytes())['ntc']
 nt=lambda t:min(range(1024),key=lambda i:abs(ntc[i]-t))
 def one(sham):
  plan=[('boot',0,100,126,811)]*48+[('boot',160,100,126,811)]*30+[('boot',270,100,126,811)]*60
  for label,v in zip(('A1','B','A2'),(811,811 if sham else 620,811)):
   plan+=[(label,840,100,126,v)]*340
  tape=''.join(f'1 {n*1000} {ma} {tp} {b} 360 {nt(20)} {nt(82)}\n' for _,n,tp,ma,b in plan)+'0 0 0 0 0 0 0 0\n'
  plain=run(a.baseline.resolve(),a.assets,tape)
  probe=run(a.observer.resolve(),a.assets,tape)
  need(plain==b''.join(l for l in probe.splitlines(keepends=True) if not l.startswith((b'I ',b'V ',b'T ',b'Q '))),'probes altered H/S/OFF')
  r=verify(probe,plan,rom,ranges)
  r['adc3_stimulus']=[811,811 if sham else 620,811]
  r['baselineUnchanged']=True
  return r
 with ThreadPoolExecutor(max_workers=2) as pool:trial,sham=pool.map(one,[False,True])
 need(trial['segments']['A1']==sham['segments']['A1'],'mixed warm baseline')
 pins()
 print(json.dumps({'scope':'EXACT_STOCK_VIRTUAL_ADC3_ONLY','trial':trial,'sham':sham},indent=2))
if __name__=='__main__':main()
