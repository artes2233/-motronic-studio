"""Isolated boundary tests on one newly calculated sample, no archive injection."""
from pathlib import Path
import sys,copy,time
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from controller import Studio
from cpu_adapter import validate,TTL_NS
s=Studio()
_,opened=s.handle('open',{'profile':'model'})
run=opened['run_id']
s.handle('next',dict(run_id=run,revision=0))
s.handle('input',dict(run_id=run,revision=0,field='air_c',value=-5))
s.handle('applied',dict(run_id=run,revision=1))
with s.cv:
    row,e=copy.deepcopy(s.first),copy.deepcopy(s.expected)
s.handle('close',{'run_id':run})
now=row['observed_monotonic_ns']
assert validate(e,row,now+TTL_NS)==TTL_NS
print('PASS inclusive TTL, fresh R3 input',run)
cases=[('run_id','other'),('source','archive'),('native_ecu',True),('model_tick_hz',1),
       ('model_sample_tick',row['model_sample_tick']+2_000_000),('model_input_tick',0),
       ('model_sample_tick',row['model_input_tick']),('slot',True),('input_rev',1.0),
       ('last_apply.run_id','other'),('last_apply.value',-4),('last_apply.sequence',True),
       ('last_apply.applied_monotonic_ns',now+1),('readings.engine_rpm_model',float('nan')),
       ('readings.intake_mux0_raw10',1024),('controls.load_pct',1),('last_apply',None),
       ('readings',{}),('readings.intake_air_model_c',-4),('observed_monotonic_ns',now+1)]
for name,value in cases:
    x=copy.deepcopy(row)
    d=x
    for part in name.split('.')[:-1]:
        d=d[part]
    d[name.split('.')[-1]]=value
    try: validate(e,x,now)
    except ValueError as exc: print('REJECT',name,str(exc))
    else: raise AssertionError(name)
try: validate(e,row,now+TTL_NS+1)
except ValueError as exc: assert str(exc)=='NO_FRESH'
else: raise AssertionError('expired')
print('PASS',len(cases)+1,'negative checks including TTL+1ns')
