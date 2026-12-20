"""Prepare only an external idle-high variant, never execute it. Keep the original negative run untouched."""
from pathlib import Path
from hashlib import sha256
import json,sys
src=Path(sys.argv[1]); dst=Path(sys.argv[2])
def hash_bytes(x):return sha256(x).hexdigest()
def sha(f):return hash_bytes(f.read_bytes())
original_sha='c09d26a0a66278f4078b6789f579765487f66071e9ff29c2edf32989fd6ba5ef'
fixed_sha='306d3bc11431ead1c85ceb3a813e0368c287077817f6b89db7f0367bea18a6a5'
main_sha='f53fbb8ae58b09dd961c3a481da22bbe81918fd03142937a5d8e7f6fd9ecae73'
passive_sha='c62d9de6a4c527282920ba4e013657c1f208314df242b880e7c1d05095653e86'
vm_sha='9ad4675e153c4adce2d0eb200c16026a293d509fd051a4415d72d8ed128e51e8'
orig=(src/'scenario.csv').read_bytes(); assert hash_bytes(orig)==original_sha
assert sha(src/'main.cpp')==main_sha and sha(src/'vm')==vm_sha
seed=Path('p05_tau/package/passive.csv');assert sha(seed)==passive_sha
negative=(src/'native'/'summary.txt').read_text()
assert 'status=reset_fail steps=19077076 cycles=255266150' in negative and 'software_resets=1' in negative
assert len((src/'native'/'snapshot_read.csv').read_text().splitlines())==2
old=b'20359388;BUS;24640;256\n';new=b'20359388;BUS;24640;1\n'
assert orig.count(old)==1
fixed=orig.replace(old,new);assert hash_bytes(fixed)==fixed_sha
pre=lambda b,t:[x for x in b.splitlines() if int(x.split(b';')[0])<t]
a,b=orig.splitlines(),fixed.splitlines()
assert len(a)==len(b) and [(x,y) for x,y in zip(a,b) if x!=y]==[(old.rstrip(),new.rstrip())]
assert pre(orig,21600000)==pre(seed.read_bytes(),21600000)
assert pre(fixed,20359388)==pre(orig,20359388)==pre(seed.read_bytes(),20359388)
assert len(pre(fixed,20359388))==7136
m=json.loads((src/'inputs.json').read_text())
assert m['main']==main_sha and m['scenario']==original_sha
m['scenario_original_negative']=original_sha
m['scenario']=fixed_sha
m['scenario_variant']='external 6040.0 idle high after final passive fixture window; no other change'
m['same_original_vm_sha256']=vm_sha
m['negative_summary']=negative.splitlines()[0]
m['negative_count']=1
dst.mkdir()
(dst/'scenario.csv').write_bytes(fixed)
(dst/'main.cpp').write_bytes((src/'main.cpp').read_bytes())
(dst/'inputs.json').write_text(json.dumps(m,indent=2)+'\n')
print(json.dumps(dict(output=str(dst),plain_pin_change='one external BUS event',unchanged_early_events=7136,scenario=fixed_sha),indent=2))

