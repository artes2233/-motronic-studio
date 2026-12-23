"""Read-only verifier of exact stock virtual 7951 lambda readiness and corrections."""
import argparse
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from hashlib import sha256
import json
from pathlib import Path
import re
import subprocess
from run_actuation import PINS, need

PC={0xc637,0xc640,0xc64c,0xc689,0xc74e,0xc757,0xca24}
RPMS=[0]*48+[160]*30+[270]*60+[840]*240
STEP=480000

def packed(pair):
    lo,hi=pair
    return 256*hi+lo

def verify(lines, bins, ranges, adc6):
    standard=[]; metadata=[]; hs=set(); pending=None; last=-1
    slot,end,steps,off=0,0,0,False
    diff=Counter(); calls=Counter(); compares=Counter(); first=None; first_hot=None
    d4s=set(); ca_slots=[]
    for line in lines:
        f=line.split()
        need(bool(f) and not off,'record after OFF or empty')
        typ=f[0]
        if typ!='L':standard.append(line)
        if typ=='OFF':
            need(f==['OFF',str(len(RPMS)),str(end)] and slot==len(RPMS)
                 and not metadata and not hs and pending is None,'bad OFF')
            off=True
            continue
        need(slot<len(RPMS),'record beyond input')
        z=list(map(int,f[1:]))
        if typ=='H':
            need(len(z)==6,'invalid H width')
            mid,count,tick,pc,addr,raw=z
            need(1<=mid<=99 and mid not in hs and 0<count<=360000
                 and 0<=pc<=65535,'invalid H identity')
            lo,hi=ranges[mid-1]
            need(lo<=addr<hi and bins[addr-32768]==raw,'invalid H addr or RAW')
            hs.add(mid);metadata.append((tick,'H'))
        elif typ=='S':
            need(len(z)==14,'invalid S width')
            ix,lo,hi,n,rpm,nh,*ram=z
            need(ix==slot and lo==end and n>steps and rpm==RPMS[slot]*1000
                 and (slot+1)*STEP<=hi<(slot+1)*STEP+200 and nh==len(hs)
                 and all(0<=b<=255 for b in ram),'invalid S payload')
            need(all(lo<=tick<(hi if kind=='H' else (slot+1)*STEP)
                     for tick,kind in metadata),'evidence outside window')
            if slot>=138:d4s.add(ram[2])
            slot,end,steps=slot+1,hi,n;metadata=[];hs.clear()
        elif typ=='L':
            need(len(z)==20,'invalid L width')
            ix,t,pc,nxt,*b=z
            need(ix==slot and t>last and pc in PC and 0<=nxt<=65535
                 and all(0<=x<=255 for x in b),'invalid L identity')
            last=t;metadata.append((t,'L'));calls[pc]+=1
            c1,b7,_b6,_c5,d0,d2,d4,_cd,adc,ceiling,*_=b
            if pc==0xc74e:
                operand=b[10]
                need(nxt==(0xc750 if d4>operand else 0xc75c),'D4 comparator branch disagrees')
                compares[(d4,operand,nxt)]+=1
            elif pc==0xc757 and first_hot is None:first_hot=t
            elif pc==0xc637 and adc6==450:
                need(adc==112 and not(c1&1) and nxt==0xc651,'neutral branch not rejected at C637')
            elif pc==0xc64c:
                need(pending is None and nxt==0xca24 and c1&0xa7==0x27 and b7&0x40
                     and adc==adc6//4 and d0==91 and d2<=ceiling,'invalid pre-call condition')
                pending=(t,packed(b[12:14]),packed(b[14:16]),False)
            elif pc==0xca24:
                need(pending and not pending[3] and t>pending[0] and adc==adc6//4
                     and packed(b[14:16])==pending[2],'foreign CA24 entry')
                pending=(*pending[:3],True)
                if first is None:first=t
            elif pc==0xc689 and pending:
                need(pending[3] and t>pending[0] and adc==adc6//4 and packed(b[12:14])==pending[1],
                     'missing CA24 or pre-commit 44DE changed')
                delta=packed(b[14:16])-pending[2]
                need(delta in ({7,8} if adc6==111 else {-7,-8} if adc6==650 else set()),
                     'unexpected correction sign or magnitude')
                diff[delta]+=1;ca_slots.append(slot);pending=None
        else:raise ValueError('unexpected record type')
    need(off and len(d4s)==1 and compares and calls[0xc64c]==calls[0xca24]==sum(diff.values())
         and all(i>=138 for i in ca_slots),'unqualified terminal witness')
    passes=sum(n for (_d,_o,p),n in compares.items() if p==0xc750)
    need(passes==calls[0xc757],'missing gate decisions')
    if adc6==450 and passes:
        need(calls[0xc637]==passes and calls[0xc640]==0,'neutral control missing')
    return standard,dict(scope='EXACT_STOCK_VIRTUAL_ONLY',model_seconds=end/12000000,d4_raw=d4s.pop(),
        first_temperature_pass_tick=first_hot,first_ca24_tick=first,ca24=calls[0xca24],
        gate_compare=[{'d4':d,'operand':o,'next_pc':hex(p),'count':n} for (d,o,p),n in sorted(compares.items())],
        r26_delta_counts=dict(sorted(diff.items())),windows=slot,clean_off=True)

def run_raw(exe,assets,tape):
    p=subprocess.run([str(exe),'stand_zero.boot.csv'],cwd=assets,input=tape.encode('ascii'),capture_output=True,timeout=170)
    need(p.returncode==0 and not p.stderr,'worker failed or reported diagnostics')
    return p.stdout

def main():
    p=argparse.ArgumentParser(description=__doc__)
    for k in ('baseline','observer','assets','ranges'):p.add_argument(k,type=Path)
    p.add_argument('--ect',type=int,nargs='+',default=[35,47,48,49,50,51,55,82])
    p.add_argument('--adc6',type=int,nargs='+',choices=(111,450,650),default=[111,450,650])
    a=p.parse_args()
    def pins():
        for f,h in PINS.items():need(sha256((a.assets/f).read_bytes()).hexdigest()==h,'pin '+f)
    pins()
    ntc=json.loads((a.assets/'normal_dme31.json').read_bytes())['ntc']
    need(len(ntc)==1024,'thermistor table')
    nth=lambda t:min(range(1024),key=lambda i:abs(ntc[i]-t))
    intervals=[tuple(int(x,16) for x in y) for y in re.findall(r'{0x([0-9A-F]{4}),0x([0-9A-F]{4})}',a.ranges.read_text())]
    need(len(intervals)==99,'invalid monitor ranges')
    rom=(a.assets/'7951.bin').read_bytes()
    def one(case):
        ect,adc=case
        m0,m1=nth(20),nth(ect)
        need(abs(ntc[m1]-ect)<=2,'target outside NTC table')
        inp=''.join(f'1 {rpm*1000} 126 100 811 {adc} {m0} {m1}\n' for rpm in RPMS)+'0 0 0 0 0 0 0 0\n'
        plain=run_raw(a.baseline.resolve(),a.assets,inp)
        probed=run_raw(a.observer.resolve(),a.assets,inp)
        standard,r=verify(probed.decode('ascii').splitlines(),rom,intervals,adc)
        filtered=b''.join(x for x in probed.splitlines(keepends=True) if not x.startswith(b'L '))
        need(plain==filtered and plain.decode('ascii').splitlines()==standard,'instrumentation changed H/S/OFF')
        r.update(ect_target=ect,ect_table_c=ntc[m1],mux1_raw=m1,iat_target=20,mux0_raw=m0,adc6_raw=adc,
                 baseline_unchanged=True,universal_ect_onset=None)
        return r
    with ThreadPoolExecutor(max_workers=3) as ex:
        result=list(ex.map(one,[(e,c) for e in a.ect for c in a.adc6]))
    pins()
    print(json.dumps(result,indent=2))
if __name__=='__main__':main()
