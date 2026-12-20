#!/usr/bin/env python3
import sys,subprocess,json,hashlib
from pathlib import Path
from verify import check
root=Path(__file__).resolve().parent
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
if len(sys.argv)!=4:raise SystemExit('replay.py B25.bin mask.bin NEW_OUTPUT_DIR')
rom,mask,d=map(lambda x:Path(x).resolve(),sys.argv[1:])
pins=json.loads((root/'input_pins.json').read_text())
assert sha(rom)==pins['B25.bin'] and sha(mask)==pins['mask.bin']
d.mkdir(exist_ok=False)
exe=d/'observer'
subprocess.run(['g++','-std=c++17','-O2',str(root/'trace_consumer.cpp'),'-o',str(exe)],check=True,timeout=60)
r=subprocess.run([str(exe),str(rom),str(mask),str(root/'scenario.csv'),str(d),'48000000'],input=(root/'commands.txt').read_bytes(),capture_output=True,timeout=60,check=True)
(d/'worker_stdout.log').write_bytes(r.stdout)
(d/'worker_stderr.log').write_bytes(r.stderr)
old=json.loads((root/'reference_output_hashes.json').read_text())
assert all(sha(d/n)==h for n,h in old.items())
for n in ['consumer_bus.csv','consumer_context.csv','summary.txt']:
 assert sha(root/n)==sha(d/n)
result=check(d,d/'consumer_links.csv')
assert sha(d/'consumer_links.csv')==sha(root/'consumer_links.csv')
print(json.dumps({'replayed_outputs':len(old),'new_witnesses_identical':3,'result':result},indent=2))
