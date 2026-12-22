"""Passive exact Zero Cal probes: independent sensor trajectories; no wire or edits."""
import argparse,json
from pathlib import Path
from hashlib import sha256
import subprocess
from collections import defaultdict
from concurrent.futures import ThreadPoolExecutor
from offline_matrix import NTC_SHA,BOOT_SHA,MASK_SHA,raw
ZERO='f0ddb26d396827a4e8e8911abcc824057a2149f74b69284499ce6bb1d63f88fb'
COLD=[(48,0,100,126),(28,130,100,126),(40,220,100,126),(50,380,100,126),(40,600,100,126),(120,840,100,126)]
OVER=[(48,0,100,126),(30,160,100,126),(60,270,100,126),(80,840,100,126),
      (80,1200,210,330),(80,1800,290,470),(65,2400,345,550),(80,2400,100,88),
      (100,1900,100,88),(100,1200,100,99),(80,840,100,126)]
TARGET={'cold':(16,18),'overrun':(49,50,55,80)}
def sha(x):return sha256(x).hexdigest()
def need(ok,why):
    if not ok:raise ValueError(why)
def tape(by,name,v):
    ect=by(v if name=='cold' else 82);air=by(20)
    rows=[]
    for n,rpm,tps,maf in COLD if name=='cold' else OVER:
        for _ in range(n):
            m=v if name=='overrun' and 443<=len(rows)<623 else maf
            rows.append(f'1 {rpm*1000} {m} {tps} 811 360 {air} {ect}\n')
    return (''.join(rows)+'0 0 0 0 0 0 0 0\n').encode(),len(rows)
def main():
    p=argparse.ArgumentParser(description=__doc__)
    for x in ('worker','assets','ntc'):p.add_argument(x,type=Path)
    p.add_argument('worker_sha')
    a=p.parse_args()
    raw(a.assets/'7951.bin',ZERO);raw(a.assets/'mask.bin',MASK_SHA);raw(a.assets/'boot.csv',BOOT_SHA)
    raw(a.worker,a.worker_sha)
    ntc=json.loads(raw(a.ntc,NTC_SHA))['ntc']
    by=lambda t:min(range(1024),key=lambda i:abs(ntc[i]-t))
    def one(job):
        name,v=job
        stream,n=tape(by,name,v)
        p=subprocess.run([str(a.worker.resolve()),'boot.csv'],cwd=a.assets,input=stream,capture_output=True,timeout=150)
        need(p.returncode==0 and p.stderr.strip()==b'RAM_MAP_COPY 99 8191 20480 20734 20986 24270','probe signature')
        rows=p.stdout.splitlines();out=rows[-1].decode()
        need(out.startswith(f'OFF {n} '),'not a completed fixture')
        keys=defaultdict(list);pending=[]
        slot=0
        for l in rows[:-1]:
            tag,*f=l.split()
            if tag==b'H':
                i,c,t,pc,addr,v0=map(int,f)
                need(1<=i<=99 and 0x54fc<=addr<0x5ece and c>0,'bad map read')
                pending.append((i,c,t,pc,addr,v0))
            elif tag==b'S':
                j,st,en,steps,rpm,c,*ram=map(int,f)
                need(slot==j and c==len(pending) and len({r[0] for r in pending})==c,'unjoined map records')
                for i,c,t,pc,addr,v0 in pending:
                    need(st<=t<=en,'unjoined timestamp')
                    keys[i].append((j,c,t,pc,addr,v0))
                slot+=1;pending=[]
            else:raise ValueError('unexpected worker row')
        need(slot==n and not pending,'wrong window count')
        checks={}
        for i in TARGET[name]:
            l=keys.get(i,[])
            checks[i]=dict(windows=len(l),byte_reads=sum(x[1] for x in l),first=None if not l else l[0],last=None if not l else l[-1])
        return dict(case=name,selector=v,n=n,off=out,tape_sha=sha(stream),stdout_sha=sha(p.stdout),
                    map_ids=sorted(keys),targets=checks)
    jobs=[('cold',v) for v in (20,5,30,45,20)]+[('overrun',v) for v in (88,96,100,126,88)]
    with ThreadPoolExecutor(max_workers=4) as pool:
        result=list(pool.map(one,jobs))
    need(result[0]==result[4] and result[5]==result[9],'positive control changed between repeats')
    need(all(x['windows']==120 for u in (result[0],result[2]) for x in u['targets'].values()),'cold effect no longer reproduced')
    need(not any(x['windows'] for u in (result[1],result[3],result[8]) for x in u['targets'].values()),'wrong negative control')
    need(all(x['windows']>0 for u in result[5:8] for x in u['targets'].values()),'overrun effect no longer reproduced')
    print(json.dumps(dict(scope='PASSIVE_VIRTUAL_RAM_NO_EDITS_NO_SERIAL',worker_sha=a.worker_sha,trials=result),indent=2))
if __name__=='__main__':main()
