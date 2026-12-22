"""Isolated stock B25 1800-RPM ADC3 reset-bounding sweeps, virtual only."""
import argparse
from concurrent.futures import ThreadPoolExecutor
from hashlib import sha256
import json
from pathlib import Path
import re
import subprocess
from verify_voltage_only import PINS

RATE=12_000_000
WIN=480_000
BASE=811
ONSET=478
RETURN=818
PARTS=[(48,0,100,126),(30,160,100,126),(60,270,100,126),(1020,1800,315,520)]
FAULT=re.compile(r'VM_FAULT cycle=(\d+) pc=0x(bd9e) reset=1 watchdog=0 drops=0 overruns=0 collisions=0')

def require(ok,why):
    if not ok: raise ValueError(why)

def adc3_at(i,target,at,ramp):
    if i<at or i>=RETURN:return BASE
    n=min(ramp,i-at+1)
    return (BASE*(ramp-n)+target*n+ramp//2)//ramp

def tape(target,at,ramp,ntc):
    closest=lambda t:min(range(1024),key=lambda k:abs(ntc[k]-t))
    air,coolant=closest(20),closest(82)
    rows=[];speeds=[]
    for n,rpm,tps,maf in PARTS:
        for _ in range(n):
            a=adc3_at(len(rows),target,at,ramp)
            rows.append(f'1 {1000*rpm} {maf} {tps} {a} 360 {air} {coolant}\n')
            speeds.append(rpm*1000)
    return ''.join(rows)+'0 0 0 0 0 0 0 0\n',speeds

def qualification(completed,speeds,stock,ranges):
    slots,end,instructions=0,0,0
    pending={}
    off=False
    for raw in completed.stdout.decode('ascii').splitlines():
        require(not off,'trailing output after OFF')
        tag,*p=raw.split()
        a=list(map(int,p))
        if tag=='H':
            require(len(a)==6,'bad H length')
            ident,count,tick,pc,addr,v=a
            require(1<=ident<=99 and ident not in pending and 1<=count<=360000 and
                0<=pc<=65535 and ranges[ident-1][0]<=addr<ranges[ident-1][1] and
                stock[addr-32768]==v,'bad map read')
            pending[ident]=tick
        elif tag=='S':
            require(len(a)==14 and slots<len(speeds),'unexpected S')
            index,start,stop,new_steps,rpm,count,*ram=a
            require(index==slots and start==end and (slots+1)*WIN<=stop<(slots+1)*WIN+200 and
                new_steps>instructions and rpm==speeds[slots] and count==len(pending) and
                all(0<=x<=255 for x in ram) and all(start<=t<stop for t in pending.values()),
                'sample or H mismatch')
            slots,end,instructions=slots+1,stop,new_steps
            pending.clear()
        elif tag=='OFF':
            require(a==[len(speeds),end] and slots==len(speeds) and not pending,'OFF mismatch')
            off=True
        else:
            raise ValueError('unsupported standard worker record: '+tag)
    require(not pending,'unbound H')
    diag=completed.stderr.decode('ascii').strip()
    out=dict(windows=slots,last_complete_tick=end,
              standard_stdout_sha256=sha256(completed.stdout).hexdigest())
    if completed.returncode==0:
        require(off and not diag,'worker success without clean OFF')
        out.update(outcome='clean_off',fault_tick=None)
    else:
        f=FAULT.fullmatch(diag)
        require(completed.returncode==3 and not off and f is not None,'unexpected worker fault: '+diag)
        tick=int(f[1])
        require(end<=tick<(slots+1)*WIN+200 and slots<len(speeds),'fault outside failed window')
        out.update(outcome='bd9e',fault_tick=tick)
    return out

AMPLITUDE=[(x,ONSET,1) for x in (811,800,760,720,680,640,620,600)]
TIMING=[(620,ONSET+d,1) for d in (-8,-4,-1,1,4,8,40)]
RAMP=[(620,ONSET,n) for n in (2,8,40,100)]
REPEAT=[(811,ONSET,1),(620,ONSET,1)]

def main():
    p=argparse.ArgumentParser(description=__doc__)
    for x in ('worker','assets','ranges'):p.add_argument(x,type=Path)
    p.add_argument('worker_sha')
    p.add_argument('--subset',choices=('first','second','all'),default='all')
    a=p.parse_args()
    worker,assets=a.worker.resolve(strict=True),a.assets.resolve(strict=True)
    def pins():
        require(sha256(worker.read_bytes()).hexdigest()==a.worker_sha,'worker pin')
        for n,h in PINS.items():require(sha256((assets/n).read_bytes()).hexdigest()==h,'pin '+n)
    pins()
    rom=(assets/'7951.bin').read_bytes()
    ranges=[tuple(int(x,16) for x in z) for z in re.findall(r'{0x([0-9A-F]{4}),0x([0-9A-F]{4})}',a.ranges.read_text())]
    ntc=json.loads((assets/'normal_dme31.json').read_bytes())['ntc']
    require(len(ranges)==99 and len(ntc)==1024,'unsupported stock fixtures')
    def one(case):
        v,t,r=case
        stream,speeds=tape(v,t,r,ntc)
        result=subprocess.run([str(worker),'stand_zero.boot.csv'],cwd=assets,input=stream.encode('ascii'),
                              capture_output=True,timeout=110)
        pread=qualification(result,speeds,rom,ranges)
        return dict(target_adc3=v,requested_onset_slot=t,ramp_windows=r,return_slot=RETURN,
                    raw_at_first_unfinished_slot=adc3_at(pread['windows'],v,t,r) if pread['outcome']=='bd9e' else None,
                    **pread)
    cases={'first':AMPLITUDE+REPEAT,'second':TIMING+RAMP,'all':AMPLITUDE+TIMING+RAMP+REPEAT}[a.subset]
    with ThreadPoolExecutor(max_workers=4) as x: rows=list(x.map(one,cases))
    if a.subset!='second':
        require(rows[0]==rows[-2] and rows[6]==rows[-1],'control/trigger repetition changed')
        require(rows[0]['outcome']=='clean_off' and rows[6]['fault_tick']==268497090,
                'different exact ab6438b anchor results')
    pins()
    print(json.dumps(dict(scope='EXACT B25 COMPAT VIRTUAL ADC3 INPUT ONLY; NO PHYSICAL CLAIM',
                          profiles=rows,voltage_scale=None,model_hz=RATE,
                          worker_sha256=a.worker_sha),indent=2))
if __name__=='__main__':main()
