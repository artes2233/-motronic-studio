"""Read-only readback qualification on a disposable UART timing candidate."""
from pathlib import Path
import json,subprocess,hashlib,sys
root=Path(__file__).resolve().parent
if not len(sys.argv)==2 or sys.argv[1] not in ('stop-edge','mid-data'):
    raise SystemExit('select an independently qualified TX timing bound')
tag=sys.argv[1]
def sha(b):return hashlib.sha256(b).hexdigest()
cwd=root/'probe-inputs'
assert sha((cwd/'7951.bin').read_bytes())=='f0ddb26d396827a4e8e8911abcc824057a2149f74b69284499ce6bb1d63f88fb'
assert sha((cwd/'mask.bin').read_bytes())=='5923ed1baf97bf52dcd9b01f62e9414239412af846ad310ae63c539a473e61b8'
assert sha((cwd/'boot.csv').read_bytes())=='416c503e269afee9b76a0995add82b8be6dce378fbaf6ba2fc8c5375ad69eb83'
base=(root/'tape.txt').read_bytes()
assert sha(base)=='d12d3c0f477c0fd9a7a987bb5288ba538b4b598e78b8054ace395c8d5ae338a0'
tape=b'\n'.join(base.splitlines()[:75])+b'\n0 0 0 0 0 0 0 0\n'
w=(root/('worker-'+tag)).resolve()
txfile=cwd/('host-'+tag+'.txt')
rxfile=cwd/('only-shared-'+tag+'.err')
txfile.write_text('16 1\n160520 165 208 1 10\n')
obs=subprocess.run([str(w),'boot.csv',str(txfile)],cwd=cwd,input=tape,capture_output=True,timeout=75)
assert obs.returncode==0 and b'OFF 75 ' in obs.stdout.splitlines()[-1],obs.stderr[-1200:]
assert b'GUEST_RX 160520' in obs.stderr and b' 165 9 32780 208 0\n' in obs.stderr
rxfile.write_bytes(obs.stderr)
r=(root/'public_idle_read_pilot.py').read_text()
r=r.replace("root/'only_shared.err'","root/'probe-inputs'/f'only-shared-{TIMING}.err'").replace("root/'worker_wire_shared'","root/f'worker-{TIMING}'")
r=r.replace("assert h((root/'m31_bootwin_q_client.py').read_bytes())","TIMING="+repr(tag)+"\nassert h((root/'m31_bootwin_q_client.py').read_bytes())",1)
r=r.replace("f'public_idle_raw_private_{sys.argv[1]}.log'","f'reference_wire_trace_{TIMING}_{sys.argv[1]}.log'")
r=r.replace("f'public_idle_receipt_{sys.argv[1]}.json'","f'reference_wire_receipt_{TIMING}_{sys.argv[1]}.json'")
script=root/f'reference_read_{tag}.py';script.write_text(r)
stats=[]
for delay in (96,160,224):
    a=subprocess.run([sys.executable,'-B',str(script),str(delay)],cwd=root,capture_output=True,timeout=90)
    if a.returncode not in (0,2):raise RuntimeError(a.stderr.decode())
    rec=json.loads((root/f'reference_wire_receipt_{tag}_{delay}.json').read_bytes())
    trace=(root/f'reference_wire_trace_{tag}_{delay}.log').read_text().splitlines()
    hit=[s for s in trace if s.startswith('GUEST_RX ')]
    stop=[s for s in trace if s.startswith(('VM_FAULT ','WIRE_END '))]
    stats.append(dict(delay=delay,read_result=rec['result'],trace_sha256=rec['transcript_sha'],boot_framing_matches=hit[:1],terminal=stop,status_counts=rec['counts']))
print(json.dumps(dict(timing_candidate=tag,worker_sha=sha(w.read_bytes()),firmware_sha=sha((cwd/'7951.bin').read_bytes()),
                      passive_stdout_sha=sha(obs.stdout),passive_stderr_sha=sha(obs.stderr),writes=0,results=stats),indent=2))
