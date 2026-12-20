"""Static/host-bootstrap preflight, no engine stepping and no spawn, socket, or guest."""
from pathlib import Path
import importlib.util,json,sys,tempfile
from types import SimpleNamespace
from preflight import BOOT_SHA, sha, verify_static
from worker_host import Host, causal_bounds
from local_ui import OneRun
case=Path(sys.argv[1])
sys.path.insert(0,str(case))
spec=importlib.util.spec_from_file_location('pinned_preflight_bridge',case/'derived_bridge.py')
b=importlib.util.module_from_spec(spec);spec.loader.exec_module(b)
h=Host(b,'e'*32,'f'*64,case)
plant=h.new_plant(b.Plant)
with tempfile.TemporaryDirectory() as tmp:
 target=Path(tmp)/'boot.csv'
 assert b.static_boot(target,plant)==BOOT_SHA==sha(target.read_bytes())
 assert not plant.tokens and h.box.seq==0 and h.box.slot==0  # no engine stepping
def bad(fn,why):
 try:fn()
 except ValueError as e:assert str(e)==why,(e,why);return
 raise AssertionError("missing negative: "+why)
assert causal_bounds(43680012,44000000,44013000,44999776)==(44003040,44013000)
bad(lambda:causal_bounds(44000000,44000000,44013000,44999776),"NOT_STRICT_CAUSAL_INTERVAL")
bad(lambda:causal_bounds(43680012,44000000,44003039,44999776),"NOT_STRICT_CAUSAL_INTERVAL")
bad(lambda:causal_bounds(43680012,44000000,44013000,44013000),"NOT_STRICT_CAUSAL_INTERVAL")
c=(case/'stock_405_model_host.cpp').read_text()
s=(case/'derived_bridge.py').read_text()
verify_static(s,c)
bad(lambda:verify_static(s,c.replace('crank.advance(dev);\n   irx.advance(dev);','irx.advance(dev);\n   crank.advance(dev);')),'NATIVE_EVENT_ORDER')
fake=OneRun(SimpleNamespace());rid=fake.run_id
right={"run_id":rid,"seq":1,"target_tick":43680000,
       "controls":{"pedal_permille":210,"brake_permille":0,"starter":False,"ambient_deci_c":200}}
bad(lambda:fake.stage(right),"NOT_CURRENT_OPERATOR_WINDOW")
fake.data={"phase":"RUNNING","run_id":rid,"status":{"next_target_tick":43680000}}
bad(lambda:fake.stage({**right,"run_id":'f'*32}),"NOT_CURRENT_OPERATOR_WINDOW")
bad(lambda:fake.stage({**right,"target_tick":43680001}),"NOT_CURRENT_OPERATOR_WINDOW")
bad(lambda:fake.stage({**right,"controls":{**right["controls"],"starter":True}}),"PEDAL_AND_BRAKE_ONLY")
bad(lambda:fake.stage({**right,"controls":{**right["controls"],"ambient_deci_c":201}}),"PEDAL_AND_BRAKE_ONLY")
assert fake.child is None and not fake.submitted
print(json.dumps({"preflight_only":"PASS","warm_boot_sha256":BOOT_SHA,"negative_invariants":10,
                  "guest_started":False,"host_plant_steps":0,"sockets_created":0,"exact_actual_rx_tick":None}))
