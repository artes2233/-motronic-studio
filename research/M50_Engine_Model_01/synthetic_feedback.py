"""Numerical feedback example, NOT a Motronic controller or a vehicle calibration."""
import csv, math, json
from pathlib import Path
from engine_model import State, Inputs
from test_engine import trajectory
D=Path(__file__).parent
initial=State(omega_rad_s=900*2*math.pi/60,filling=.21)
def load(t): return 12 if 5<=t<10 else 3
def fixed(t,s): return Inputs(.21,load(t))
def mock(t,s): return Inputs(min(1,max(0,.21+.001*(900-s.rpm))),load(t))
a,ra=trajectory(15,.01,fixed,initial); b,rb=trajectory(15,.01,mock,initial)
err=lambda rows: sum(abs(x['rpm']-900)*.01 for x in rows)
checks={'feedback_reduces_integrated_error':err(rb)<err(ra),'feedback_reduces_load_disturbance':abs(rb[999]['rpm']-900)<abs(ra[999]['rpm']-900),'recovery_within_30_model_rpm':abs(b.rpm-900)<30}
assert all(checks.values()),checks
with (D/'feedback.csv').open('w',newline='') as f:
 w=csv.writer(f);w.writerow(['time_s','fixed_rpm','mock_feedback_rpm','load_nm']);w.writerows((x['time_s'],x['rpm'],y['rpm'],x['load_nm']) for x,y in zip(ra,rb))
r={'scope':'synthetic generic feedback, not actual ECU','checks':checks,'fixed_error_rpm_s':err(ra),'mock_error_rpm_s':err(rb),'load_end_rpm':{'fixed':ra[999]['rpm'],'mock':rb[999]['rpm']},'final_rpm':{'fixed':a.rpm,'mock':b.rpm}}
(D/'feedback_result.json').write_text(json.dumps(r,indent=2)+'\n');print(json.dumps(r,indent=2))
