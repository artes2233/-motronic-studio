"""Read-only provenance gate for exact MVP-02 archives; no VM or device access."""
import argparse, csv, hashlib, io, json, pathlib, zipfile
from collections import defaultdict

PINS={
 'mvp02':'500f7b7acfc50fabc7f4dc3598d88916b7b283607549f53f3689fd10f55dff30',
 'sharelog':'662a2bf73b80e5afe821ee211a8d9b92fd03738a3056d0a48afb1ffda3e93b57',
 'rom':'57302f5be00760fae50a1a4e033a19ba7206b0709201f44d5e21f086f4536822',
 'mask':'5923ed1baf97bf52dcd9b01f62e9414239412af846ad310ae63c539a473e61b8',
 'runner':'324a105ae7320b512f907c0554addbe0fce00b3b98e45fb259d467cf6aff3445',
 'kb44':'9410df21ce2de9c35907d7c37d6e58dbd66f0ca015321aa7831ceaedd260f42a',
}
NESTED='Portativnyy_Obzor_Arkhivov_Windows.zip'
RUNS=('base','aba')
SCOPES={'trace.csv':'PASSIVE_SNAPSHOT','adc_conversions.csv':'ADC_CONVERSION_OBSERVER','maps.csv':'MAP_OBSERVER','engine_status.csv':'ENGINE_STATUS_OBSERVER','bus_outputs.csv':'BUS_OBSERVER','diagnostics.csv':'DIAGNOSTIC_OBSERVER','exchange.csv':'EXCHANGE_OBSERVER','speed.csv':'SPEED_OBSERVER'}
def sha(b): return hashlib.sha256(b).hexdigest()
def require(ok,msg):
    if not ok: raise ValueError(msg)
def open_exact(path,pin):
    b=pathlib.Path(path).read_bytes(); require(sha(b)==pin,'archive SHA mismatch'); return members(b)
def members(b):
    with zipfile.ZipFile(io.BytesIO(b)) as z:
        names=[i.filename for i in z.infolist() if not i.is_dir()]
        require(len(names)==len(set(names)),'duplicate member'); require(z.testzip() is None,'CRC mismatch')
        return {n:z.read(n) for n in names}
def verify_manifest(m):
    declared={}
    for line in m['SHA256SUMS'].decode('utf-8').splitlines():
        digest,name=line.split('  ',1); name=name.removeprefix('./')
        require(name not in declared,'duplicate declaration'); declared[name]=digest
    require(set(declared)==set(m)-{'SHA256SUMS'},'manifest coverage mismatch')
    for n,h in declared.items(): require(sha(m[n])==h,'member SHA mismatch: '+n)
    return len(declared)
def rows(b):
    f=io.StringIO(b.decode('utf-8'),newline=''); r=csv.DictReader(f,delimiter=';')
    require(r.fieldnames and len(set(r.fieldnames))==len(r.fieldnames),'invalid columns')
    out=list(r); require(all(None not in x and all(v is not None for v in x.values()) for x in out),'invalid CSV row'); return out
class Gate:
    def __init__(self,mvp,old):
        self.m=open_exact(mvp,PINS['mvp02']); prior=open_exact(old,PINS['sharelog']); nested=members(prior[NESTED]); self.counts=[verify_manifest(x) for x in (self.m,prior,nested)]
        self.nested_sha=sha(prior[NESTED]); audit=json.loads(self.m['audit.json'])
        for k,p in [('rom_sha256','rom'),('mask_sha256','mask'),('linux_runner_sha256','runner')]: require(audit[k]==PINS[p],'audit pin mismatch')
        for n,h in audit['files'].items(): require(sha(self.m[n])==h,'audit member mismatch')
        self.audit_count=len(audit['files']); self.runs={};self.data={};self.refs=[]; self.oldrefs=[]
        for n,b in nested.items():
            if n.startswith('samples/') and n.endswith('.csv'): self.oldrefs.append({'member':n,'sha256':sha(b),'archive_sha256':PINS['sharelog'],'nested_sha256':self.nested_sha})
        for run in RUNS:
            config=sha(self.m[run+'.config.json']); tape=sha(self.m[run+'.csv']); trace=sha(self.m[run+'/trace.csv'])
            rid=sha(('mvp02-run-v1\n'+PINS['mvp02']+'\n'+run+'\n'+config+'\n'+tape+'\n'+trace).encode())
            self.runs[run]={'run_id':rid,'config_sha256':config,'tape_sha256':tape,'trace_sha256':trace,'rom_sha256':PINS['rom'],'mask_sha256':PINS['mask'],'reported_runner_sha256':PINS['runner'],'scope':'ARCHIVED_LINUX_VM','execution_identity':'archive-local; not a globally authenticated run ID','treatment':'REPRODUCTION' if run=='base' else 'NEW_TREATMENT_REPORTED_BY_COORDINATOR'}
            for n,b in self.m.items():
                if not (n.startswith(run+'/') or n in (run+'.csv',run+'.config.json')): continue
                member=n.split('/')[-1]; digest=sha(b); scope=SCOPES.get(member,'CONFIG_OR_SUMMARY')
                rec={'run':run,'run_id':rid,'member':n,'sha256':digest,'scope':scope,'archive_sha256':PINS['mvp02'],'bytes':len(b),'matching_prior_members':[r['member'] for r in self.oldrefs if r['sha256']==digest]}
                if member in SCOPES:
                    self.data[n]=rows(b);rec['rows']=len(self.data[n])
                self.refs.append(rec)
        require(self.m['base/trace.csv']==nested['samples/base/trace.csv'],'baseline bytes mismatch')
        require(self.m['aba/trace.csv']!=nested['samples/base/trace.csv'],'ABA trace duplicate')
    def witness(self,run,run_id,member,source_sha256,row,expected):
        """Strict source-row match. `row` is 1-based data row, not a model tick."""
        require(run in self.runs and self.runs[run]['run_id']==run_id,'run mismatch')
        require(member.startswith(run+'/') and member in self.data,'source not in run or not observable CSV')
        require(sha(self.m[member])==source_sha256,'source SHA mismatch')
        require(type(row) is int and 1<=row<=len(self.data[member]),'row out of range')
        actual=self.data[member][row-1]; require(isinstance(expected,dict) and bool(expected) and all(k in actual and type(v) is str and actual[k]==v for k,v in expected.items()),'row values mismatch')
        return {'run_id':run_id,'member':member,'source_sha256':source_sha256,'row':row,'scope':SCOPES[member.split('/')[-1]],'observed':actual,'firmware_access':'UNKNOWN','last_change_tick':None,'physical_units':None}
    def manifest(self):
        groups=defaultdict(list)
        for r in self.refs: groups[r['sha256']].append(r['member'])
        return {'schema':'motronic-p06-mvp02-evidence-v1','task_id':'MVP-KB-02-P06-GATE','passport':'0AF 21:47; coordination MVP-02','status':'READY','scope':'VERIFIED_HOST source validation only; no new VM','pins':PINS,'manifest_checks':dict(zip(('mvp02','sharelog','sharelog_nested'),self.counts)),'audit_hash_checks':self.audit_count,'runs':self.runs,'sources':self.refs,'prior_sources':self.oldrefs,'content_groups':dict(groups),'new_vm_claims':0,'windows_receipt':'MISSING','pending_branches':{'CPU52':'NOT_ACCEPTED','ADC Gate02':'NOT_ACCEPTED','Active Map Context Adapter':'NOT_ACCEPTED','Intake67':'NOT_ACCEPTED','RAM Candidate Resolution':'NOT_ACCEPTED'},'dependencies_note':'statuses from coordinator report; no raw-byte access attempted for explicitly denied artifacts','baseline_relation':'exact byte equality of trace to ShareLog samples/base/trace.csv; does not identify execution or authenticate receipt','integration_rule':'Use run_id + member SHA + 1-based data row; preserve same-content references; do not join clocks across runs.'}
def main():
    p=argparse.ArgumentParser();p.add_argument('mvp');p.add_argument('prior');p.add_argument('out');a=p.parse_args();g=Gate(a.mvp,a.prior)
    with open(a.out,'x',encoding='utf-8') as f: json.dump(g.manifest(),f,ensure_ascii=False,sort_keys=True,indent=2);f.write('\n')
if __name__=='__main__': main()
