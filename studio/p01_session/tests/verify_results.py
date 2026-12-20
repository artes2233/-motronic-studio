"""Independent QA using the low-level math directly. Reads evidence only, never feeds API."""
import json, sys, copy, hashlib
from pathlib import Path
BASE=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(BASE/'model'))
from engine_physics import M50B25Physics
folder=Path(sys.argv[1])
http=[json.loads(l) for l in (folder/'HTTP.jsonl').read_text().splitlines()]
cli=json.loads((folder/'client_results.json').read_text())
for name,digest in {
'engine_physics.py':'4e99909f7adb90b305fbcc6de963439c8bc7df7b49d828e93d1b7d7c24299532',
'normal_dme31.json':'6102fbb19cba1ba0f39b322be2bfe02df7bcf03991f4a5a1cd74b6f547569cdf',
'plant_core.py':'2a7933e3b2e88a492bf4059aa963b7729d33a0a15aa3c723ef484dd78c1e1cfe',
'run_plant.py':'fe3e6a212b5481739bb597a0005eb7d92bc006f2f1063539f793b7e839476c28'}.items():
    assert hashlib.sha256((BASE/'model'/name).read_bytes()).hexdigest()==digest
def advance(m,load,air):
    m.set_controls(tps_pct=0,load_pct=load,ambient_c=air,ignition_on=True,starter_on=False)
    for _ in range(25):
        m.step(.01)
    s=m.s
    raw=m.to_vm_raw()
    return dict(engine_rpm_model=round(s.rpm,3),intake_air_model_c=s.ambient_c,
                intake_mux0_raw10=raw['mux0_iat'],coolant_model_c=round(s.ect_c,3),
                coolant_mux1_raw10=raw['mux1_raw'],throttle_adc2_raw10=raw['adc2_tps'],
                running_model=s.running)
def validate_run(records,changes):
    values=[x['sample'] for x in records if x['fresh']]
    run=values[0]['run_id']
    assert all(x.get('run_id')==run for x in records)
    assert records[-1]['status']=='CLOSED' and records[-1]['sample'] is None
    assert len(values)==len(changes)+1
    m=M50B25Physics(20)
    m.s.rpm,m.s.ect_c=850,88
    load,air,slot=0,20,-1
    summary=[]
    for rev,row in enumerate(values):
        assert row['run_id']==run and row['input_rev']==rev and row['slot']>slot
        assert row['source']=='HOST_PLANT_MODEL_ONLY' and row['native_ecu'] is False
        assert row['model_input_tick']==row['slot']*2_000_000
        assert row['model_sample_tick']==row['model_input_tick']+2_000_000
        while slot<row['slot']-1:
            advance(m,load,air)
            slot+=1
        ctrl=None
        if rev:
            receipt=row['last_apply']
            assert receipt['run_id']==run and receipt['sequence']==rev
            assert receipt['apply_model_tick']==row['model_input_tick']
            assert receipt['accepted_monotonic_ns']<=receipt['applied_monotonic_ns']<=row['observed_monotonic_ns']
            assert (receipt['field'],receipt['value'])==changes[rev-1]
            assert len([x for x in records if x.get('receipt')==receipt and x['status']=='APPLIED'])==1
            ctrl=advance(copy.deepcopy(m),load,air)
            if receipt['field']=='load_pct':load=receipt['value']
            else:air=receipt['value']
        else:
            assert row['slot']==0 and row['last_apply'] is None
        expected=advance(m,load,air)
        assert expected==row['readings']
        assert row['controls']==dict(load_pct=load,air_c=air,throttle_pct=0,starter_on=False,ignition_on=True)
        slot+=1
        summary.append(dict(rev=rev,apply_tick=row['model_input_tick'] if rev else None,
                            tick=row['model_sample_tick'],rpm=expected['engine_rpm_model'],
                            mux0=expected['intake_mux0_raw10'],controls=row['controls'],
                            previous_controls_math_only=ctrl))
    return dict(run_id=run,observations=summary)
runs=[r['response']['run_id'] for r in http if r['http']==201]
assert len(runs)==len(set(runs))==3
assert cli[0]['run_id'] not in runs
queues={}
confirmed=set()
issued=set()
for r in http:
    obj=r['response']
    assert obj['native_started'] is False and r['end_ns']>=r['start_ns']
    if obj['status']=='BLOCKED_NATIVE_PROFILE':
        assert obj['run_id'] is None and obj['source'] is None
    if obj['status']=='QUEUED':
        q=obj['queue']
        assert q['applied'] is False and 'applied_monotonic_ns' not in q
        queues[q['run_id'],q['sequence']]=q
    if obj['status']=='APPLIED':
        a=obj['receipt']
        k=a['run_id'],a['sequence']
        q=queues[k]
        assert all(q[n]==v for n,v in a.items() if n!='applied_monotonic_ns')
        confirmed.add(k)
    if not obj['fresh']:
        assert obj['sample'] is None
        continue
    row=obj['sample']
    k=row['run_id'],row['input_rev']
    assert k not in issued
    issued.add(k)
    assert not k[1] or k in confirmed
    assert row['observed_monotonic_ns']<=r['end_ns']
    assert 0<=obj['age_ns_at_delivery']<=1_250_000_000
    assert r['route']=='next'
    if r['label']=='delayed poll':
        assert obj['age_ns_at_delivery']>500_000_000
assert len([r for r in http if r['response']['status']=='BLOCKED_NATIVE_PROFILE'])==2
assert sorted(r['response']['status'] for r in http if r['label']=='concurrent next')==['FRESH_MODEL','NO_FRESH']
assert any(r['label'].startswith('expired first') and r['response']['status']=='NO_FRESH' for r in http)
checks=[validate_run([r['response'] for r in http if r['response'].get('run_id')==runs[0]],
                     [('load_pct',25),('air_c',-10)]),
        validate_run(cli,[('air_c',-10),('load_pct',25),('air_c',20),('load_pct',0)])]
print(json.dumps(dict(status='VERIFIED_HOST',logged_http=len(http),verified_math_samples=8,
                      profile='BLOCKED_NATIVE_PROFILE',native_sessions=0,checks=checks),indent=2))
