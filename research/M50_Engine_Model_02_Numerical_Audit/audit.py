"""Read-only numerical audit of isolated synthetic plant; no ECU or transport."""
import csv, hashlib, json, math, pathlib, sys, types, zipfile
from dataclasses import replace
D=pathlib.Path(__file__).resolve().parent
p=pathlib.Path(sys.argv[1]); raw=p.read_bytes(); sha=hashlib.sha256(raw).hexdigest()
assert sha=='e96ea8834f0694ac589aae6520de8e8775b65673b1d32638f4fac72f3e6de59c'
with zipfile.ZipFile(p) as z:
 assert z.testzip() is None
 src=z.read('engine_model.py')
(D/'engine_model_01_reference.py').write_bytes(src)
m=types.ModuleType('plant01');sys.modules[m.__name__]=m;exec(compile(src,'engine_model.py','exec'),m.__dict__)
base=m.Params()
# Hypothetical sensitivity perturbations, not engineering tolerances or fitted ranges.
def scenario(t):
 if t<1: return m.Inputs(.24,0,35,False)
 if t<5: return m.Inputs(.24,3,0,True)
 if t<8: return m.Inputs(.50,3,0,True)
 if t<11: return m.Inputs(.50,15,0,True)
 if t<15: return m.Inputs(.24,3,0,True)
 return m.Inputs(.15,0,0,False)
def run(param,dt):
 s=m.State(); out={}
 for i in range(round(20/dt)):
  s,o=m.step(s,scenario(i*dt),dt,param)
  if (i+1) in [round(t/dt) for t in (1,5,8,11,15,20)]:out[round((i+1)*dt)]=s.rpm
 return out,s.coolant_c
rows=[]
for label,param in [('baseline',base),('geometry_2494cc',replace(base,displacement_m3=.002494))]+[(f'{k}_{f}',replace(base,**{k:getattr(base,k)*f})) for k in ('inertia_kg_m2','manifold_tau_s','volumetric_efficiency','thermal_capacity_j_k','cooling_w_k') for f in (.8,1.2)]:
 vals,temp=run(param,.01);rows.append({'case':label,**{f'rpm_{t}s':v for t,v in vals.items()},'temp_end_c':temp})
with (D/'sensitivity.csv').open('w',newline='') as f:w=csv.DictWriter(f,fieldnames=rows[0]);w.writeheader();w.writerows(rows)
conv=[]
for dt in (.02,.01,.005,.0025,.00125):
 vals,temp=run(base,dt);conv.append({'dt_s':dt,**{f'rpm_{t}s':v for t,v in vals.items()},'temp_end_c':temp})
with (D/'convergence.csv').open('w',newline='') as f:w=csv.DictWriter(f,fieldnames=conv[0]);w.writeheader();w.writerows(conv)
# Exact within-step comparison for frozen negative acceleration, not actual engine braking.
s=m.State(omega_rad_s=.1);u=m.Inputs(.2,0,0,False);dt=.01
s1,o=m.step(s,u,dt);a=o['net_nm']/base.inertia_kg_m2;tstop=-s.omega_rad_s/a;exact=s.omega_rad_s*tstop/2
invalid=[]
for field,val in [('inertia_kg_m2',0),('inertia_kg_m2',-1),('manifold_tau_s',0),('thermal_capacity_j_k',0),('volumetric_efficiency',-1),('cooling_w_k',-1),('fuel_energy_j_kg',float('nan'))]:
 try:
  s2,o=m.step(m.State(omega_rad_s=100),m.Inputs(),.01,replace(base,**{field:val}));outcome='accepted_invalid_parameter'
 except Exception as e:outcome=type(e).__name__
 invalid.append({'field':field,'value':str(val),'result':outcome})
ref=conv[-1]; result={'scope':'isolated synthetic plant numerical audit only; no ECU or physical measurements','input_sha256':sha,'source_sha256':hashlib.sha256(src).hexdigest(),'sensitivity_runs':len(rows),'convergence_runs':len(conv),'max_sample_rpm_difference_vs_finest':{str(r['dt_s']):max(abs(r[f'rpm_{t}s']-ref[f'rpm_{t}s']) for t in (1,5,8,11,15,20)) for r in conv},'stop_angle_rad':{'v1':s1.angle_rad,'constant_accel_reference':exact,'ratio':s1.angle_rad/exact,'stop_time_s':tstop},'invalid_parameters':invalid,'geometry_reference':{'source':'BMW AG TIS, E34 525i, Engine in General M50 B25, issue 12/2007; https://workshop-manuals.com/bmw/5_series_e34/525i_m50_sal/3_technical_data/11__engine_(m50)/0__engine_general/3_td__engine_in_general_m50_b_25/','cylinders':6,'bore_mm':84,'stroke_mm':75,'displacement_cm3':2494,'status':'documentary geometry only'},'limits':['No fitted parameter ranges.','Existing observations mix start/end step values.','No independent physical comparison or ECU integration.']}
(D/'audit.json').write_text(json.dumps(result,indent=2,allow_nan=False)+'\n');print(json.dumps(result,indent=2))
