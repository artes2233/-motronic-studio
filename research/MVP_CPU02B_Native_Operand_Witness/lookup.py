"""Read-only lookup of a specific native store witness. No interpolation or hardware access."""
from pathlib import Path
import csv,json,hashlib,argparse

def sha(b):return hashlib.sha256(b).hexdigest()
# Exact release pin, not a trust-on-first-use policy. New releases need explicit coordinator approval.
MANIFEST_SHA='e65c42c9bc491901d3e0238b0ce67c8cdce111aa05f4dd6e5c1fc913d3d2e116'
class Evidence:
    def __init__(self,folder):
        p=Path(folder);raw=(p/'adapter_manifest.json').read_bytes()
        if sha(raw)!=MANIFEST_SHA:raise ValueError('unaccepted evidence profile')
        self.m=json.loads(raw);self.chains={};self.frames={}
        for n,h in self.m['members'].items():
            if sha((p/n).read_bytes())!=h:raise ValueError('member SHA mismatch: '+n)
        for name,target,key in [('chains.csv',self.chains,'store44d8_step'),('frame_links.csv',self.frames,'store_step')]:
            with (p/name).open(newline='') as f:
                for r in csv.DictReader(f):
                    run=r['run'];identity=self.m['runs'][run]
                    if r['source_trace_sha256']!=identity['trace_sha256'] or r['scenario_sha256']!=identity['scenario_sha256']:raise ValueError('identity mismatch')
                    k=(run,int(r[key]));
                    if k in target:raise ValueError('duplicate key')
                    target[k]=r
    def lookup(self,run,trace_sha,tape_sha,store_step):
        d=self.m['runs'].get(run)
        if not d or trace_sha!=d['trace_sha256'] or tape_sha!=d['scenario_sha256']:raise ValueError('run/source mismatch')
        key=(run,store_step);r=self.chains.get(key)
        return {'schema':'motronic.cpu.store-evidence/v1','status':'EXACT_MODEL_STORE' if r else 'UNKNOWN','identity':{'archive_sha256':self.m['archive_sha256'],'run':run,'trace_sha256':trace_sha,'scenario_sha256':tape_sha,'store_step':store_step,'prefix_sha256':d['prefix_sha256'],'operand_sha256':d['operand_sha256']},'store':r,'frame':self.frames.get(key),'scope':'model instruction access only; no assertion of latest value at arbitrary tick, sensor age or physical pulse width'}
if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('folder');p.add_argument('run');p.add_argument('trace_sha');p.add_argument('tape_sha');p.add_argument('store_step',type=int);a=p.parse_args();print(json.dumps(Evidence(a.folder).lookup(a.run,a.trace_sha,a.tape_sha,a.store_step),indent=2))
