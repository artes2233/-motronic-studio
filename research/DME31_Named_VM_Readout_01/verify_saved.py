#!/usr/bin/env python3
import hashlib,importlib.util,json,sys
from pathlib import Path
base=Path(sys.argv[1]).resolve()
spec=importlib.util.spec_from_file_location('virtual_adapter',Path(__file__).with_name('run_dme31_virtual.py'))
fn=importlib.util.module_from_spec(spec)
sys.dont_write_bytecode=True
spec.loader.exec_module(fn)
proof=json.loads((base/'receipt.json').read_bytes())
assert proof['schema']=='motronic405.dme31.named-stock-vm-test.v1'
assert proof['status']=='PASS_VIRTUAL_NAMED_STATUS_THREE_VALUES'
assert proof['vm_pins']['launcher_sha256']==hashlib.sha256(Path(fn.__file__).read_bytes()).hexdigest()
assert len(proof['runs'])==6
for obs,(k,v,t) in zip(proof['runs'],fn.CASELIST):
    raw_tape=(base/k/'input_tape.csv').read_bytes()
    sig=hashlib.sha256(raw_tape).hexdigest()
    recreated=fn.verify(base/k,v,t,obs['private_session_id'],sig)
    assert recreated==obs,(k,'source mismatch')
print('PASS_SAVED_EVIDENCE_ONLY; six captures; no VM execution')
