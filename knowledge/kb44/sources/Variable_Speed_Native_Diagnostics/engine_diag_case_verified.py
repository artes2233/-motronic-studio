"""Offline B25 engine/K-line coexist discriminator (no hardware backend).
Run: python3 -B engine_diag_case.py plan|run|audit [new_case_dir]
"""
import csv, hashlib, json, os, re, subprocess, sys
from bisect import bisect_right
from collections import Counter
from fractions import Fraction as Q
from pathlib import Path
from generate_tau_cap127 import PINS, ROM, MASK, sha, rows, source

BASE=Path('tau_cap127_idle_high_1711')
BASE_SC='306d3bc11431ead1c85ceb3a813e0368c287077817f6b89db7f0367bea18a6a5'
MAIN='f53fbb8ae58b09dd961c3a481da22bbe81918fd03142937a5d8e7f6fd9ecae73'
VER='2bdc107ed1ff98e0f76973f29fa3e8d3d3d5f8494b51807ee3600c2cb4b1f7b9'
F=720_000
T0=80*F
q=Q(20,31)
s=1+(1-q)*Q(6+40,6+54)
# (source phase counts, derivative dt_new/dt_old at the endpoints)
segments=[(6,1,q),(40,q,q),(6,q,1),(6,1,s),(54,s,s),(6,s,1)]
sp=[0]; tp=[Q(0)]
for n,a,b in segments:
    sp.append(sp[-1]+n*F)
    tp.append(tp[-1]+n*F*(a+b)/2)
assert sp[-1]==tp[-1]
T1=T0+sp[-1]
H0=T0+int(tp[1]); H1=T0+int(tp[2])

def shift(t):
    if t<=T0 or t>=T1:return t
    i=bisect_right(sp,t-T0)-1
    n,a,b=segments[i]
    u=t-T0-sp[i]
    return T0+round(tp[i]+a*u+(b-a)*u*u/(2*n*F))

def build():
    assert sha(BASE/'scenario.csv')==BASE_SC and sha(BASE/'main.cpp')==MAIN
    assert all(sha(p)==x for p,x in PINS.items())
    r=rows(BASE/'scenario.csv')
    assert all(k in ('BOARD','BUS','HSI','P23','ADC') for _,k,_,_ in r)
    assert all((i==1 and v in (0,1)) for _,k,i,v in r if k=='HSI')
    assert r.count((20359388,'BUS',24640,1))==1
    # Change only the times of original HSI1 and P23 events; stable input ties.
    out=sorted((shift(t) if k in ('HSI','P23') else t,j,k,i,v)
               for j,(t,k,i,v) in enumerate(r))
    b=[(t,k,i,v) for t,_,k,i,v in out]
    for cond in (lambda t,k:t<=T0,lambda t,k:t>=T1,
                 lambda t,k:k not in ('HSI','P23')):
        assert [x for x in r if cond(x[0],x[1])]==[x for x in b if cond(x[0],x[1])]
    for kind in ('HSI','P23'):
        x=[(t,i,v) for t,k,i,v in b if k==kind]
        assert all(u[0]<v[0] and u[2]!=v[2] for u,v in zip(x,x[1:])),kind
    periods=Counter(y[0]-x[0] for x,y in zip([a for a in b if a[1]=='HSI'],
                           [a for a in b if a[1]=='HSI'][1:])
                    if H0+F<=x[0]<y[0]<=H1-F)
    assert set(periods)=={1935,1936,9677,9678},periods
    blob=''.join(';'.join(map(str,x))+'\n' for x in b).encode()
    meta=dict(mode='virtual patterned plant plus native read-only diagnostic',
      source_b25_sha=PINS[ROM],source_mask_sha=PINS[MASK],source_main_sha=MAIN,
      base_scenario_sha=BASE_SC,case_scenario_sha=hashlib.sha256(blob).hexdigest(),
      legacy_cycles_start=T0,legacy_cycles_final_rephase=T1,
      rate_scale_high_window_legacy=[H0,H1],
      high_short_and_gap_delta_histogram=periods,
      derivative_ratio=[str(q),str(s)],same_analog_events=True,
      case_event_count=len(b),retimed_event_count=sum(t!=r[j][0] for t,j,*_ in out),
      tick_unit='legacy model cycles, one equals three exact UART tau',
      hardware=False)
    return b,blob,meta

def readcsv(path):
    with path.open() as p: return list(csv.DictReader(p,delimiter=';'))

def audit(d):
    b,blob,meta=build()
    assert (d/'scenario.csv').read_bytes()==blob
    assert json.loads((d/'inputs.json').read_text())==json.loads(json.dumps(meta))
    assert sha(d/'main.cpp')==MAIN
    script=Path('verify_f8_mailbox_transport.py')
    assert sha(script)==VER
    # Reuse the independently exercised structural wire/TI/RI/REQ/FE proof.
    # Adapt only layout and add exact STOP/uart.bin/native output cross-witness.
    txt=script.read_text()
    def swap(a,b):
        nonlocal txt
        assert txt.count(a)==1,a;txt=txt.replace(a,b)
    swap("da,db=map(pathlib.Path,sys.argv[1:3])\nmain_sha=sys.argv[3]\ncommit,undo=map(int,sys.argv[4:6]);assert 0<commit<undo",
         "main_sha=MAIN\ncommit=T0\nundo=H1")
    swap("A=D\n assert sha(D.parent/'main.cpp')==main_sha","A=D/'native'\n assert sha(D/'main.cpp')==main_sha")
    swap("(D.parent/(D.name+'.log')).read_text()", "(D/'native.log').read_text()")
    swap(" C=q('client.csv')\n", """ assert (A/'uart.bin').read_bytes()==bytes(b for _,_,b in completed)
 C=q('client.csv')
 stop_rows=[c for c in C if c['event']=='STOP']
 assert len(stop_rows)==1610 and all((r['data'],r['bit9'],r['stop'])==('0','1','0') for r in stop_rows)
""")
    txt=txt[:txt.index('\nra=audit(da)')]
    ctx=dict(globals(),MAIN=MAIN, T0=T0,H1=H1)
    exec(compile(txt,str(script),'exec'),ctx)
    a,c=ctx['audit'](BASE),ctx['audit'](d)
    assert a['preamble_ID']==c['preamble_ID']
    counts={}
    for k in ('prefix_wire','prefix_tester','prefix_rx_delivered','prefix_snap'):
        old=a.pop(k);new=c.pop(k);assert old==new,(k,len(old),len(new));counts[k]=len(old)
    assert counts['prefix_snap']>=12
    assert a['wakes'][0]==c['wakes'][0]
    assert T1+4*F<c['close_legacy']<193_000_000
    assert c['wakes'][1]>193_000_000 and c['post_new_ID_ADC0']==777

    def speeds(d):
        return [(int(r['response_cycle']),int(r['data_hex'].split()[0],16))
                for r in readcsv(d/'native/snapshot_read.csv')
                if (r['epoch'],r['command'],r['address'])==('1','1','cd')]
    def window(data,lo,hi):return [(t,v) for t,v in data if 3*lo<t<3*hi]
    ccd,acd=speeds(d),speeds(BASE)
    hi=window(ccd,H0+F,H1-F); ahi=window(acd,H0+F,H1-F)
    post=window(ccd,T1+4*F,c['close_legacy'])
    assert len(hi)>=2 and all(v>=50 for t,v in hi),hi
    assert len(ahi)>=2 and all(v<50 for t,v in ahi),ahi
    assert len(post)>=2 and all(v<50 for t,v in post),post
    life=readcsv(d/'native/lifecycle.csv')
    # 2FA1 is a main-loop wake-poll bypass, not an active-session drop.
    # All actual bypass observations during this established epoch must retain C7.0.
    bypass=[r for r in life if r['event']=='native_gate_reject']
    assert bypass and all(
       r['generation']=='1' and c['wakes'][0]<int(r['cycle'])<c['close_legacy']
       and H0-F<int(r['cycle'])<H1+F and r['pc']=='2fa1' and r['next']=='3063'
       and int(r['cd'],16)>=int(r['threshold'],16)==50
       and int(r['c7_before'],16)==int(r['c7_after'],16)==1
       for r in bypass),bypass[:2]
    assert not any(r['event']=='native_gate_reject' for r in readcsv(BASE/'native/lifecycle.csv'))
    bypass_hist=Counter(int(r['cd'],16) for r in bypass)

    # Every CMD08's analog source as well as the returned payload is proven:
    # assert 2B83 sampled the last applicable modeled ADC0 event.
    inp=[(t,v) for t,k,i,v in b if (k,i)==('ADC',0)]
    ap=[t for t,v in inp];av=[]
    for r in readcsv(d/'native/adc_conversions.csv'):
        if (r['pc'],r['command'])!=('2b83','8'):continue
        t,z=int(r['cycle']),int(r['raw10'])
        assert z==inp[bisect_right(ap,t)-1][1],(t,z)
        av.append([t,z])
    # 22 validated CMD08 responses do not imply 22 conversion starts.
    # Associate each observed PC=2B83 start with its actual accepted response window.
    replies=readcsv(d/'native/snapshot_read.csv')
    ends=[int(r['response_cycle']) for r in replies]
    starts_by_reply={}
    for t,z in av:
        i=bisect_right(ends,3*t)
        assert i<len(replies)
        r=replies[i]
        assert r['command']=='8' and r['reply']=='fb' and r['parameter']=='0', (t,z,r)
        p=[int(x,16) for x in r['data_hex'].split()]
        assert z==256*p[0]+p[1]
        starts_by_reply.setdefault(i,[]).append(t)
    assert set(starts_by_reply)=={i for i,r in enumerate(replies) if r['command']=='8'}
    assert len(starts_by_reply)==22 and len({z for t,z in av})>=3
    repeated=[dict(epoch=replies[i]['epoch'],seq_hex=replies[i]['seq'],start_legacy=t)
              for i,t in starts_by_reply.items() if len(t)>1]
    stat=dict(status='PASS_NATIVE_STOCK_DIAG_ALONGSIDE_VARIABLE_MODEL_INPUT',model_only=True,
              baseline=a,treatment=c,identical_prefix=counts,
              treatment_hi_cd=hi,baseline_same_window_cd=ahi,treatment_return_low_cd=post,
              native_adc0_cmd08_samples_legacy=av,
              active_session_wake_poll_bypass_cd_raw=bypass_hist,
              adc0_cmd08_conversion_starts=len(av),repeated_adc0_start_witnesses=repeated,profile=meta)
    print(json.dumps(stat,indent=2))

def main():
    method=sys.argv[1]
    d=Path(sys.argv[2]) if len(sys.argv)>2 else Path('engine_diag_tau_v1')
    if method=='audit':audit(d);return
    b,blob,meta=build()
    assert (BASE/'main.cpp').read_text()==source()
    print(json.dumps(meta,indent=2),flush=True)
    if method=='plan':return
    assert method=='run'
    d.mkdir()
    (d/'main.cpp').write_bytes((BASE/'main.cpp').read_bytes())
    (d/'scenario.csv').write_bytes(blob)
    (d/'inputs.json').write_text(json.dumps(meta,indent=2)+'\n')
    exe=d/'vm'
    subprocess.run(['g++','-O2','-std=c++17','-fwrapv','-Ip05_tau/package/src',
                    str(d/'main.cpp'),'-o',str(exe)],check=True)
    with (d/'native.stdout').open('w') as o,(d/'native.log').open('w') as e:
        run=subprocess.run([str(exe.resolve()),ROM,MASK,str(d/'scenario.csv'),str(d/'native'),
           '20000000','0','0','43'],env={'PATH':os.environ['PATH']},stdout=o,stderr=e)
    print((d/'native/summary.txt').read_text())
    assert run.returncode==0,run.returncode
    audit(d)

if __name__=='__main__':main()


