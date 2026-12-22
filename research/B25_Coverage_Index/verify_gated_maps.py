"""Paired exact B25 tests for #7 gate and #56 receiver source."""
from argparse import ArgumentParser
from hashlib import sha256
from pathlib import Path
from concurrent.futures import ThreadPoolExecutor
import json
import subprocess

PINS={
 '7951.bin':'57302f5be00760fae50a1a4e033a19ba7206b0709201f44d5e21f086f4536822',
 'mask.bin':'5923ed1baf97bf52dcd9b01f62e9414239412af846ad310ae63c539a473e61b8',
 'normal_dme31.json':'fdfaf316ae5ef8a31e0e59ce77fb63403aed41e9385a45f83698edb91124cf60',
 'stand_zero.boot.csv':'416c503e269afee9b76a0995add82b8be6dce378fbaf6ba2fc8c5375ad69eb83',
}
def require(ok,why):
    if not ok: raise RuntimeError(why)
def digest(b): return sha256(b).hexdigest()

def main():
    p=ArgumentParser(description=__doc__)
    for name in ('baseline','observed','assets'): p.add_argument(name,type=Path)
    a=p.parse_args()
    def pins():
        for k,h in PINS.items(): require(digest((a.assets/k).read_bytes())==h,k)
    pins()
    ntc=json.loads((a.assets/'normal_dme31.json').read_bytes())['ntc']
    code=lambda t:min(range(1024),key=lambda i:abs(ntc[i]-t))
    start=[(0,48,100,126),(160,30,100,126),(270,60,100,126)]
    scenarios=[('warm',20,82,start+[(840,140,100,126),(1800,200,315,520),(840,140,100,126)]),
               ('cold',-20,-20,start+[(840,140,100,126),(1100,140,175,200),(840,140,100,126)])]
    def run(job):
        name,iat,ect,stages=job
        tape=(''.join(f'1 {rpm*1000} {maf} {tps} 811 360 {code(iat)} {code(ect)}\n'*n for rpm,n,tps,maf in stages)+'0 0 0 0 0 0 0 0\n').encode()
        def launch(worker):
            r=subprocess.run([str(worker.resolve()),'stand_zero.boot.csv'],cwd=a.assets,input=tape,capture_output=True,timeout=180)
            require(r.returncode==0,(name,worker.name,r.returncode,r.stderr.decode(errors='replace')))
            return r.stdout.splitlines(keepends=True),r.stderr.splitlines()
        old,stderr0=launch(a.baseline)
        new,witness=launch(a.observed)
        require(not stderr0 and len(witness)==1 and witness[0].startswith(b'M ') and old==new,
                (name,'witness absent or changed H/S/OFF'))
        n=sum(n for _,n,_,_ in stages)
        slots=[int(l.split()[1]) for l in old if l.startswith(b'S ')]
        require(slots==list(range(n)) and old[-1].startswith(f'OFF {n} '.encode()),(name,'incomplete run'))
        reads={}
        for line in old:
            if line.startswith(b'H '):
                _,k,count,*_=line.split();k=int(k);reads[k]=reads.get(k,0)+int(count)
        gate,varied,addr,val,skip,other,zero,rx,nonzero=map(int,witness[0].split()[1:])
        require(gate==skip==zero>0 and varied==other==0 and (addr,val)==(0xEAF8,0x7C),
                (name,'unexpected #7 gate',witness))
        require(rx>0 and not nonzero and 7 not in reads and 56 not in reads and
                all(reads.get(i,0)>0 for i in (8,9,55)),(name,'unexpected receiver or map reads'))
        return dict(scenario=name,IAT_requested=iat,ECT_requested=ect,mux0=code(iat),mux1=code(ect),
                    stages=stages,windows=n,off=old[-1].decode().strip(),tape_sha256=digest(tape),
                    HSOFF_sha256=digest(b''.join(old)),gate_reads_EAF8_7C=gate,gate_skips_9637=skip,
                    zero_W44D6_publications=zero,port6041_reads=rx,port6041_nonzero=nonzero,map_reads=reads)
    with ThreadPoolExecutor(max_workers=2) as pool: rows=list(pool.map(run,scenarios*2))
    require(rows[:2]==rows[2:],'replications differ')
    pins()
    print(json.dumps(dict(profile='EXACT_STOCK_B25_12MHZ',assets=PINS,
                          baseline_sha256=digest(a.baseline.read_bytes()),
                          observed_sha256=digest(a.observed.read_bytes()),repetitions=2,results=rows[:2]),indent=2))
if __name__=='__main__':main()
