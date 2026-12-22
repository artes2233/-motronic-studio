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
a,b,end = 150,300,500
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
                rpm,maf,_,_=plant.step(d,mean(refs),sign,loaded * min(1., (j-a+1)/20.) if a<=j<b else 0.0)
                rpm,th=round(take[j]['rpm']*1000),tps
                maf=control[j]['maf']
            wire=f'1 {rpm} {maf} {th} 811 360 728 240\n'
            tape.append(wire);p.stdin.write(wire);p.stdin.flush()
            for _ in range(104):
                line=p.stdout.readline()
                if not line:
                    err=p.stderr.read()
                    rc=p.wait(timeout=10)
                    assert rc==3 and 'VM_FAULT' in err and 'reset=1' in err, (i,rc,err)
                    data=''.join(tape)
                    replay=subprocess.run([str(plain),'stand_zero.boot.csv'],input=data,cwd=assets,text=True,capture_output=True,timeout=120)
                    assert replay.returncode==rc and replay.stderr==err and replay.stdout==''.join(trace)
                    return rows, dict(vm_fault=err.strip(), attempted_slot=i, attempted_model_rpm=rpm/1000,
                                      last_complete_row=rows[-1]), sha256(data.encode()).hexdigest()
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
                             map25=25 in hit,map87=87 in hit,maf=maf,pos=plant.position, h2=h[5]/(t1-t0), h3=h[12]/(t1-t0)))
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


take=json.loads(Path(sys.argv[6]).read_text())['rows']
control=json.loads(Path(sys.argv[7]).read_text())['rows']
load = float(sys.argv[4])
sign = int(sys.argv[5])
rows,off,tape=run(100,sign,load)
for j,r in enumerate(rows): r['pos']=None
low=[i for i in range(a,min(b,len(rows))) if 475<=rows[i]['rpm']<=525]
witness = {str(i):rows[i] for i in sorted(set([a-1,a,b-1,b,b+25,end-1]+low)) if i<len(rows)}
print(json.dumps(dict(load_nm=load,sign=sign,below525_count=len(low),min_rpm=min(w['rpm'] for w in rows[a:b]),
    phase=[tail(z) if z else None for z in (rows[:a],rows[a:b],rows[b:])],
    off=off,tape_sha256=tape,replay_equal_except_passive_X=True,witness=witness,
    rows=rows),indent=2))
