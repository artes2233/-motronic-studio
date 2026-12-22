"""Same-time sham, late recovery, and candidate sign comparison for virtual B25 only."""
from pathlib import Path
from statistics import mean
import json,sys
base=Path(sys.argv[1])
arms={}
for p in sorted(base.glob('*.json')):
    if not p.stat().st_size: continue
    d=json.loads(p.read_text())
    arms[(d['load_nm'],d['sign'])]=d
assert set(arms)=={(load,sign) for load in (0,3,7,10) for sign in (-1,0,1)}
B0,B1=150,300
def tail(a):
    a=a[-25:]
    return dict(rpm=round(mean(r['rpm'] for r in a),2),span=round(max(r['rpm'] for r in a)-min(r['rpm'] for r in a),2),
      h2=round(mean(r['h2'] for r in a),5),h3=round(mean(r['h3'] for r in a),5),pos=round(mean(r['pos'] for r in a),5),
      B6_set=sum(r['b6'] for r in a),count=len(a))
def found(r,fn):
    return next((round((i-B1)*.04,2) for i in range(B1,len(r)-24)
         if all(fn(j) for j in range(i,i+25))),None)
out=[]
for (load,sign),d in sorted(arms.items()):
    if not load: continue
    s=arms[0,sign];r=d['rows'];q=s['rows']
    assert d['replay_equal_except_passive_X'] and s['replay_equal_except_passive_X']
    assert r[:B0]==q[:B0]
    assert isinstance(s['off'],str)
    a1=tail(r[:B0])
    pk=min(z['rpm'] for z in r[B0:B1])
    b=tail(r[B0:B1])
    apos=isinstance(d['off'],str)
    late=tail(r[B1:]) if apos else None
    sham_late=tail(q[B1:])
    rel=float(round(b['rpm']-tail(q[B0:B1])['rpm'],2)) if len(r)>=B1 else None
    err=round(late['rpm']-a1['rpm'],2) if late else None
    matched=round(late['rpm']-sham_late['rpm'],2) if late else None
    rep=dict(load_nm=load,sign=sign,A1=a1,B=b,min_B_rpm=pk,A2=late,A2_sham=sham_late,
             b_deficit_vs_sham=rel,A2_error_vs_A1=err,A2_error_vs_sham=matched,
             A2_pass=bool(late and abs(err)<=25 and late['span']<=20),
             return_vs_A1_s=found(r,lambda j:abs(r[j]['rpm']-a1['rpm'])<=25) if apos else None,
             return_vs_sham_s=found(r,lambda j:abs(r[j]['rpm']-q[j]['rpm'])<=25) if apos else None,
             off=d['off'],sham_off=s['off'],sha=[d['tape_sha256'],s['tape_sha256']])
    out.append(rep)
for o in out:
    ctl=next(x for x in out if x['load_nm']==o['load_nm'] and x['sign']==0)
    o['B_gain_vs_disconnected_relative_to_each_sham']=round(o['b_deficit_vs_sham']-ctl['b_deficit_vs_sham'],2) if o['b_deficit_vs_sham'] is not None and ctl['b_deficit_vs_sham'] is not None else None
    o['test_pass']=bool(o['A2_pass'] and o['B_gain_vs_disconnected_relative_to_each_sham'] is not None and o['B_gain_vs_disconnected_relative_to_each_sham']>=10)
print(json.dumps(dict(scope='sign hypotheses only; not board proof',air_c=20,coolant_c=82,tps_raw=100,
  model_window_s=.04,a1_s=6,load_s=6,recovery_s=20,num_runs=len(arms),
  result='PASS' if any(all(x['test_pass'] for x in out if x['sign']==sign) for sign in (-1,1)) else 'FAIL',
  pass_scope='recovery to original settled phase within 25 rpm, tail range at most 20 rpm, at least 10 rpm less disturbance than disconnected relative to own sham at every load',
  arms=out),indent=2))

