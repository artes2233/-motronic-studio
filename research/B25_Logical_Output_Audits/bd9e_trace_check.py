"""Compare the baseline and a disposable read-only trace build (stock virtual B25)."""
import argparse
from concurrent.futures import ThreadPoolExecutor
from hashlib import sha256
import json
from pathlib import Path
import subprocess
from verify_voltage_only import PINS, need

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    for key in ("baseline","observer","assets"):
        parser.add_argument(key,type=Path)
    args=parser.parse_args()
    assets=args.assets.resolve(strict=True)
    baseline=args.baseline.resolve(strict=True)
    observer=args.observer.resolve(strict=True)
    def pins():
        for k,h in PINS.items():
            need(sha256((assets/k).read_bytes()).hexdigest()==h,k)
    pins()
    ntc=json.loads((assets/'normal_dme31.json').read_bytes())['ntc']
    nt=lambda t:min(range(1024),key=lambda i:abs(ntc[i]-t))
    air,coolant=nt(20),nt(82)
    cases=[(w,v) for w in (baseline,observer) for v in (620,811)]
    def run(case):
        worker,b=case
        spans=[(0,48,100,126,811),(160,30,100,126,811),(270,60,100,126,811),
               (1800,340,315,520,811),(1800,340,315,520,b),(1800,340,315,520,811)]
        tape=''.join(f'1 {r*1000} {m} {d} {v} 360 {air} {coolant}\n'*n
                     for r,n,d,m,v in spans)+'0 0 0 0 0 0 0 0\n'
        return subprocess.run([str(worker),'stand_zero.boot.csv'],cwd=assets,
                              input=tape.encode('ascii'),capture_output=True,timeout=120)
    with ThreadPoolExecutor(max_workers=2) as pool:
        results=list(pool.map(run,cases))
    compact={}
    sd=lambda b:sha256(b).hexdigest()
    for b,x,y in zip((620,811),results[:2],results[2:]):
        rc=3 if b==620 else 0
        need(x.returncode==y.returncode==rc and x.stdout==y.stdout,'unchanged normal output')
        trace=[s.decode('ascii') for s in y.stderr.splitlines() if s.startswith(b'BDTRACE ')]
        need(x.stderr==b''.join(s for s in y.stderr.splitlines(keepends=True)
                                 if not s.startswith(b'BDTRACE ')),'unchanged diagnostic')
        windows=[s for s in x.stdout.splitlines() if s.startswith(b'S ')]
        compact[b]=dict(exit=rc,windows=len(windows),stdout_sha256=sd(x.stdout))
        if b==811:
            need(not trace and not x.stderr and len(windows)==1158 and
                 x.stdout.splitlines()[-1]==b'OFF 1158 555840006','clean control')
            continue
        need(len(windows)==559 and len(trace)==4096 and
             x.stderr==b'VM_FAULT cycle=268497090 pc=0xbd9e reset=1 watchdog=0 drops=0 overruns=0 collisions=0\n',
             'unexpected reset')
        events=[
            'ACTUAL_EQ 267660004 DA90 112 60038 3 1',
            'ACTUAL_EQ 267664152 BDCA 16 11553 2 1',
            'COMMIT 267726658 E83F 112 60058 0 5',
            'PROMOTE 267726664 E83F 112 60058 3 5',
            'ACTUAL_EQ 267726670 E842 112 60058 3 0',
            'C4_CHANGE 268497058 BDEE 400 401',
            'PRE 268497082 BD9E',
            'RESET 268497090 BD9E',
        ]
        def exact(prefix):
            matches=[v for v in trace if v.startswith('BDTRACE '+prefix+' ')]
            need(len(matches)==1,'not unique: '+prefix)
            return matches[0]
        selected=[exact(p) for p in events]
        positions=list(map(trace.index,selected))
        need(positions==sorted(set(positions)) and
             'T2=EA99' in selected[2] and 'T2=EA9A' in selected[4] and
             'R5C=FFFF' in selected[2] and
             all(' H=0' in v for v in selected[2:]),'unexpected signal progression')
        fallen=trace[positions[4]+1:positions[-1]]
        need(not any(v.split(' ')[1] in ('COMMIT','PROMOTE','ACTUAL_EQ','HSO0_CHANGE') for v in fallen),
             'HSO0 did not stay inactive')
        compact[b].update(manifest_ticks=771420,cam_delay_from_insert=6,
                          final_counter_byte=[400&255,401&255],
                          trace_count=len(trace),trace_selected=selected,
                          fault=x.stderr.decode().strip())
    pins()
    print(json.dumps(dict(scope='stock virtual 7951 only', model_clock_hz=12000000,
                          audit=compact),indent=2))

if __name__=='__main__':main()
