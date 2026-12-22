"""Stock VM only: compare feedback at idle against an equal-duration sham."""
from pathlib import Path
from hashlib import sha256
from statistics import mean
import subprocess, sys, json
from prospective_iac import assert_pins
from rotor_iac import Rotor

plain, obs, assets = map(lambda x: Path(x).resolve(strict=True), sys.argv[1:4])
pins = {p: sha256(p.read_bytes()).hexdigest() for p in (plain,obs)}
assert_pins(assets)
boot = [0]*48+[160]*30+[270]*60+[840]*150
a,b,end = 50,100,150
off = '0 0 0 0 0 0 0 0\n'

def run(tps, sign, loaded):
    plant=Rotor()
    trace=[]; tape=[]; rows=[]; refs=[]; d=None; lasttick=None
    with subprocess.Popen([str(obs),'stand_zero.boot.csv'],cwd=assets,text=True,bufsize=1,
                          stdin=subprocess.PIPE,stdout=subprocess.PIPE,stderr=subprocess.PIPE) as p:
        for i in range(len(boot)+end):
            j=i-len(boot); hit=set(); x=h=None
            if j<0:
                rpm,maf,th=boot[i]*1000,126,100
            else:
                assert d is not None and len(refs)==50
                rpm,maf,_,_=plant.step(d,mean(refs),sign,3.0 if loaded and a<=j<b else 0.0)
                rpm,th=(760000 if sign<0 else 920000) if loaded and a<=j<b else 840000,tps
                maf=126
            wire=f'1 {rpm} {maf} {th} 811 360 728 240\n'
            tape.append(wire);p.stdin.write(wire);p.stdin.flush()
            for _ in range(104):
                line=p.stdout.readline()
                if not line: raise RuntimeError(f'Worker stopped at {i}: {p.stderr.read()}')
                tag,*r=line.split()
                vals=list(map(int,r))
                if tag!='X': trace.append(line)
                if tag=='X':
                    assert x is None and len(vals)==6
                    x=vals
                elif tag=='H':
                    assert vals[0] not in hit
                    hit.add(vals[0])
                elif tag=='J1':
                    assert h is None and len(vals)==17
                    h=vals
                elif tag=='S':
                    s,t0,t1,_,rr,cnt,cd,*_=vals
                    assert s==i and rr==rpm and cnt==len(hit)
                    assert lasttick is None or t0==lasttick
                    assert x[:2]==[s,t1] and h[:3]==[s,t0,t1]
                    assert 0<=h[5]<=t1-t0 and 0<=h[12]<=t1-t0 and t1>t0
                    d=(h[12]-h[5])/(t1-t0);lasttick=t1
                    if -50<=j<0: refs.append(d)
                    if j>=0:
                        rows.append(dict(rpm=rpm/1000,cd=cd*40,diff=d,b6=bool(x[2]&2),
                             map25=25 in hit,map87=87 in hit,maf=maf,pos=plant.position))
                    break
            else: raise RuntimeError('No complete window')
        p.stdin.write(off);p.stdin.flush()
        finish=p.stdout.readline();trace.append(finish)
        assert finish==f'OFF {len(boot)+end} {lasttick}\n'
        assert p.wait(timeout=10)==0 and not p.stderr.read() and not p.stdout.read()
    data=''.join(tape)+off
    r=subprocess.run([str(plain),'stand_zero.boot.csv'],input=data,cwd=assets,text=True,capture_output=True,timeout=120)
    assert r.returncode==0 and not r.stderr and r.stdout==''.join(trace)
    return rows,finish.strip(),sha256(data.encode()).hexdigest()

def tail(rows):
    r=rows[-25:]
    return dict(windows=len(rows),rpm=round(mean(x['rpm'] for x in r),2),cd=round(mean(x['cd'] for x in r),2),
        span=round(max(x['rpm'] for x in r)-min(x['rpm'] for x in r),2),
        diff=round(mean(x['diff'] for x in r),5),maf=round(mean(x['maf'] for x in r),2),
        b6=sum(x['b6'] for x in rows),map25=sum(x['map25'] for x in rows),map87=sum(x['map87'] for x in rows))

results=[]
for tps, sign in ((100,-1),(100,1),(140,-1),(140,1)):
    data,offout,tape_hash=run(tps,sign,True)
    results.append(dict(tps=tps,B_input_rpm=760 if sign<0 else 920,
        phase=[tail(x) for x in (data[:a],data[a:b],data[b:])],off=offout,tape_sha256=tape_hash))
assert_pins(assets)
print(json.dumps(dict(scope='fixed-speed isolated response check; not a running closed-loop model',
    replay_equal_except_passive_X=True, runs=results),indent=2))

