"""Fixed inputs to discriminate B25 valve-command drift from model feedback."""
from pathlib import Path
from hashlib import sha256
from concurrent.futures import ThreadPoolExecutor
from statistics import mean
from prospective_iac import assert_pins
import json,sys,subprocess
plain,obs,assets=[Path(p).resolve(strict=True) for p in sys.argv[1:4]]
assert_pins(assets)
want=('4d86fdcded97679423ffded867e9201dcf07dd11d56e348c7d2534209a87540c',
'3f0af0df95a69c299e06a8b83d28ebbaf54853e02b2c3daa43d6a686d8f17176')
boot=[0]*48+[160]*30+[270]*60+[840]*150
n=1375
def worker(exe,data):
    p=subprocess.run([str(exe),'stand_zero.boot.csv'],input=data,cwd=assets,capture_output=True,timeout=220)
    assert p.returncode==0 and not p.stderr,(p.returncode,p.stderr)
    return p.stdout.splitlines(keepends=True)
def run(arm):
    j0,speed=arm
    inp=[speed if j0<=i<j0+50 else 840 for i in range(n)]
    tape=(''.join(f'1 {r*1000} 126 100 811 360 728 240\n' for r in boot+inp)+'0 0 0 0 0 0 0 0\n').encode()
    raw=worker(obs,tape);q=worker(plain,tape)
    assert [l for l in raw if not l.startswith(b'X ')]==q
    i=-1;h=x=None;prev=None;flags=set();rows=[]
    for l in raw:
        k,*v=l.split()
        v=list(map(int,v))
        if k==b'J1':
            assert len(v)==17 and h is None
            h=v
        if k==b'X':
            assert len(v)==6 and x is None
            x=v
        if k==b'H':
            assert v[0] not in flags
            flags.add(v[0])
        if k==b'S':
            i+=1;s,t0,t1,_,rpm,n_maps,cd,*_=v
            assert prev is None or t0==prev
            assert h[:3]==[s,t0,t1] and x[:2]==[s,t1] and s==i and n_maps==len(flags)
            d=t1-t0
            assert 0<=h[5]<=d and 0<=h[12]<=d
            prev=t1
            if i>=len(boot):
                j=i-len(boot)
                assert rpm==1000*inp[j]
                rows.append(dict(i=j,t_s=round(.04*j,2),input_rpm=inp[j],ecu_cd_rpm=cd*40,hso2=h[5]/d,hso3=h[12]/d,
                    diff=(h[12]-h[5])/d,idle=bool(x[2]&2),map25=25 in flags,map87=87 in flags,
                    cb_raw=x[3],at4006=x[4],at465a=x[5]))
            h=x=None;flags=set()
    assert len(rows)==n and raw[-1].decode().strip()==f'OFF {len(boot)+n} {prev}'
    return dict(at=j0,rpm_pulse=speed,off=raw[-1].decode().strip(),tape_sha256=sha256(tape).hexdigest(),rows=rows)

def check_pins():
    assert_pins(assets)
    assert tuple(sha256(p.read_bytes()).hexdigest() for p in (plain,obs))==want
check_pins()
with ThreadPoolExecutor(max_workers=5) as p:
    arms=list(p.map(run,[(n+1,840),(50,760),(50,920),(1100,760),(1100,920)]))
check_pins()
print(json.dumps(dict(scope='controller only, fixed inputs, stand use only',model_window_s=.04,
      raw_fixed=dict(maf=126,tps=100,adc3=811,adc6=360,mux0=728,mux1=240),coolant_c=82,intake_c=20,replay_exact=True,arms=arms)))

