"""Run exactly three fresh local stock-model sessions with a fixed set of nine jobs."""
import argparse, json, secrets, subprocess, tempfile
from pathlib import Path
from engine_dme31_bridge import capture, install_probe, pins, ROOT, ENV, J, S
from verify_saved_named9 import NAMES,verify_saved

def main():
    a=argparse.ArgumentParser(description=__doc__)
    a.add_argument('new_output',type=Path)
    o=a.parse_args().new_output.resolve()
    install_probe()
    o.mkdir(mode=0o700,exist_ok=False)
    scales=pins()
    (o/'static_named_PRG_proof.json').write_bytes(J(scales.evidence))
    with tempfile.TemporaryDirectory(prefix='offline_named9_worker_') as d:
        worker=Path(d)/'stock_r3_named9'
        subprocess.run(['/usr/bin/g++','-O2','-std=c++17','-fwrapv',str(ROOT/'stock_405_model_host.cpp'),'-o',str(worker)],
                       cwd=ROOT,env=ENV,check=True,timeout=40)
        wsha=S(worker.read_bytes())
        for role in NAMES:
            z=capture(o,role,worker,scales,'phase_control',feedback=False,fault=False,count=117,p22=role!='p22_idle_control')
            view={'role':role,'status':z['status'],'native_named_rows':len(z['dme31_status_observations']),
                  'native_close_tick':z['native_close_tick'],'failure':z['failure']}
            print(json.dumps(view,sort_keys=True),flush=True)
            if z['status']!='PASS':raise SystemExit('Failed scope retained in '+role)
    result=verify_saved(o)
    batch=secrets.token_hex(16)
    (o/'receipt.json').write_bytes(J({**result,'native_worker_sha256':wsha,'batch_nonce':batch,'host_socket_guard':'ENFORCED_SECCOMP',
      'original_source_pins':json.loads((ROOT/'original_source_pins.json').read_text()),
      'source_hashes':{f.name:S(f.read_bytes()) for f in sorted(ROOT.iterdir()) if f.is_file()},
      'session_ids':{n:S(J([batch,n,result['roles'][n]['run_sha256'],result['roles'][n]['input_tape_sha256']])) for n in NAMES},
      'generated_fresh_sessions':3,'physical_sessions':0,'PRG_executed':False,'GUI':'NOT_RUN'}))
    print(json.dumps(result,sort_keys=True),flush=True)
if __name__=='__main__':main()
