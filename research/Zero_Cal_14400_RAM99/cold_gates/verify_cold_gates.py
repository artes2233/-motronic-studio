"""Read-only comparison of three Zero Cal virtual crank trajectories."""
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from hashlib import sha256
import argparse,json,subprocess
from collections import Counter
from offline_matrix import raw, MASK_SHA,BOOT_SHA,NTC_SHA,need
ZERO='f0ddb26d396827a4e8e8911abcc824057a2149f74b69284499ce6bb1d63f88fb'
LONG=[(48,0),(80,140),(60,180),(80,230),(90,310),(70,435),(70,610),(85,840)]
SHORT=[(48,0),(30,160),(60,270),(140,840)]
JOBS=[('long20',20,LONG,'0378d06897c49abaaf2c758875a5a2761ad50e461f08714d41ce3d8d329c271e',(534,450,450),1874,1741),
      ('long-20',-20,LONG,'809197f41944ee82c2e2f89b8871fbde193fbf135e53672ec2bf2ef1fcf58518',(534,534,534),2214,2081),
      ('short20',20,SHORT,'96a0ee43cced0c005789a6d725887197a364f004207e7fa85a8720ce93b4cd25',(229,90,90),377,261)]
def main():
    p=argparse.ArgumentParser(description=__doc__)
    for key in ('baseline','observer','assets'):p.add_argument(key,type=Path)
    a=p.parse_args()
    raw(a.assets/'7951.bin',ZERO);raw(a.assets/'mask.bin',MASK_SHA);raw(a.assets/'boot.csv',BOOT_SHA)
    ntc=json.loads(raw(a.assets/'normal_dme31.json',NTC_SHA))['ntc']
    def trial(job):
        name,temp,stages,stdout_pin,expected,count,phase_count=job
        t=min(range(1024),key=lambda i:abs(ntc[i]-temp))
        tape=(''.join(f'1 {rpm*1000} 126 100 811 360 {t} {t}\n'*n for n,rpm in stages)+'0 0 0 0 0 0 0 0\n').encode()
        results=[subprocess.run([str(w.resolve()),'boot.csv'],cwd=a.assets,input=tape,
                                capture_output=True,timeout=160) for w in (a.baseline,a.observer)]
        x,y=results; need(x.returncode==y.returncode==0 and x.stdout==y.stdout and sha256(x.stdout).hexdigest()==stdout_pin,
                          'different or incomplete '+name)
        need(x.stderr.strip()==b'RAM_MAP_COPY 99 8191 20480 20734 20986 24270','unexpected baseline')
        gates=[list(map(int,l.split()[1:])) for l in y.stderr.splitlines() if l.startswith(b'Z_GATE ')]
        need(gates and y.stderr.splitlines()[0]==x.stderr.strip(),'observer gate provenance')
        hit=Counter()
        for l in x.stdout.splitlines():
            if l.startswith(b'H '):hit[int(l.split()[1])]+=1
        need(tuple(hit[i] for i in (2,3,4))==expected and not any(hit[i] for i in (23,24,31,32)),'map evidence')
        def take(pc,nx=None):
            return sum(k[4] for k in gates if k[0]==pc and (nx is None or k[1]==nx))
        need(take(0x9849,0x984F)==count and take(0x9857)==take(0x9857,0x985A)==count,
             'target check not in measured branch')
        need(not any(k[0]==0x9857 and k[3]&1 for k in gates) and
             sum(k[4] for k in gates if k[0]==0x9857 and k[3]&0x40)==phase_count and
             not any(take(pc) for pc in (0x98C0,0x98D3,0x98E6,0x9A16)),'target execution present')
        return dict(case=name,temp_requested=temp,mux0_1=t,tape_sha=sha256(tape).hexdigest(),
                    stdout_sha=stdout_pin,off=x.stdout.splitlines()[-1].decode(),
                    window_counts={i:hit[i] for i in (2,3,4,23,24,31,32)},gate_rows=gates)
    with ThreadPoolExecutor(max_workers=3) as e: out=list(e.map(trial,JOBS))
    digest=lambda w:sha256(w.read_bytes()).hexdigest()
    print(json.dumps(dict(scope='PASSIVE_ZERO_CAL_RAM_UNCHANGED',baseline=digest(a.baseline),observer=digest(a.observer),
                          gate_columns=['PPC','next_PC','B6_2','BF_6_0','count','first_tick','last_tick'],results=out),indent=2))
if __name__=='__main__':main()
