"""MVP-KB-02: pinned ALG02 -> Evidence Gate reference translation (offline)."""
import argparse,csv,hashlib,io,json,pathlib,zipfile,zipimport,importlib.util
from collections import Counter
PINS={'gate':'a9d2574e6c4b55aa52752b44a783a7f475f07f3816ffe88f8bf257c57c87e352','alg':'52db4502371ea524ec5ecce883bfe346505e62dea1261cc666a67890a0900a84','native':'500f7b7acfc50fabc7f4dc3598d88916b7b283607549f53f3689fd10f55dff30','prior':'662a2bf73b80e5afe821ee211a8d9b92fd03738a3056d0a48afb1ffda3e93b57'}
ALIASES={'MVP-ROOT-ADC-ABA-01/base':'base','MVP-ROOT-ADC-ABA-01/aba':'aba'}
TICKS={'maps.csv':'cycle','trace.csv':'cycles','exchange.csv':'ack_cycle'}
QUALITY='POST_INSTRUCTION_OBSERVER_START_TICK_NOT_ACTUAL_MAP_READ'
def sha(b):return hashlib.sha256(b).hexdigest()
def req(ok,msg):
    if not ok:raise ValueError(msg)
def exact(path,pin):
    b=pathlib.Path(path).read_bytes();req(sha(b)==pin,'archive pin mismatch')
    with zipfile.ZipFile(io.BytesIO(b)) as z:
        names=[x.filename for x in z.infolist() if not x.is_dir()];req(len(set(names))==len(names) and z.testzip() is None,'bad archive');m={n:z.read(n) for n in names}
    sums=dict((n,h) for h,n in (l.split('  ',1) for l in m['SHA256SUMS'].decode().splitlines()));req(set(sums)==set(m)-{'SHA256SUMS'},'manifest coverage');req(all(sha(m[n])==h for n,h in sums.items()),'member hash');return m
class Bridge:
    def __init__(self,native,prior,gate,alg):
        gm=exact(gate,PINS['gate']);self.alg=exact(alg,PINS['alg'])
        # Load only the already independently accepted, exact pinned module.
        loader=zipimport.zipimporter(str(pathlib.Path(gate).resolve())); spec=importlib.util.spec_from_loader('evidence_gate',loader);module=importlib.util.module_from_spec(spec);loader.exec_module(module)
        self.g=module.Gate(native,prior)
        req(self.g.manifest()==json.loads(gm['release_manifest.json']),'gate manifest mismatch')
    def translate(self,r):
        alias=r['run_id'];req(alias in ALIASES,'unknown ALG alias');run=ALIASES[alias];member=r['member'];req(member.startswith(run+'/') and member.split('/')[-1] in TICKS,'wrong run/member')
        req(r['archive_sha256']==PINS['native'] and r['rom_sha256']==self.g.runs[run]['rom_sha256'],'archive/ROM mismatch')
        line=r['line'];req(type(line) is int and line>=2,'invalid header-inclusive line')
        raw=r['raw'];req(isinstance(raw,dict),'raw required')
        tick=r['tick'];req(type(tick) is int and str(tick)==raw.get(TICKS[member.split('/')[-1]]),'tick mismatch')
        w=self.g.witness(run,self.g.runs[run]['run_id'],member,r['member_sha256'],line-1,raw)
        req(w['observed']==raw,'partial or extra raw values')
        return {'run_id':w['run_id'],'alg_run_alias':alias,'archive_sha256':PINS['native'],'rom_sha256':r['rom_sha256'],'member':member,'member_sha256':w['source_sha256'],'source_line':line,'data_row':w['row'],'model_tick':tick,'scope':w['scope'],'tick_quality':QUALITY if member.endswith('/maps.csv') else ('ACK_OBSERVER_TICK' if member.endswith('/exchange.csv') else 'PASSIVE_SNAPSHOT_TICK'),'firmware_access':'UNKNOWN','last_change_tick':None,'physical_units':None}
    def maprefs(self):
        for i,r in enumerate(csv.DictReader(io.StringIO(self.alg['map_observations.csv'].decode()),delimiter=','),2):
            req(r.pop('quality')==QUALITY,'unexpected map quality');raw={k:r.pop(k) for k in ('cycle','kind','pc','axis_d2','axis_cd','axis_c9','descriptor_raw','table_ptr','result_q8_8','consumer_before_or_after')};r['line']=int(r['line']);r['tick']=int(r['tick']);r['raw']=raw;yield 'map_observations.csv:'+str(i),r
    def refs(self):
        yield from self.maprefs()
        def walk(x,path):
            if isinstance(x,dict):
                if 'member' in x:yield path,x
                else:
                    for k,v in x.items():yield from walk(v,path+'/'+k)
            elif isinstance(x,list):
                for i,v in enumerate(x):yield from walk(v,path+'/'+str(i))
        for name in ('report.json','frame_changes.json'):yield from walk(json.loads(self.alg[name]),name)
    def build(self):
        index={};links={};counts=Counter()
        for loc,r in self.refs():
            v=self.translate(r); key=sha(json.dumps([v[k] for k in ('run_id','member','member_sha256','data_row')],separators=(',',':')).encode());req(key not in index or index[key]==v,'conflicting identity');index[key]=v;req(loc not in links,'duplicate derived locator');links[loc]=key;counts[loc.split(':')[0].split('/')[0]]+=1
        return {'schema':'motronic-p06-alg-gate-bridge-v1','scope':'VERIFIED_HOST; archive references only; no causality, VM or physical claims','pins':PINS,'alias_to_run_id':{a:self.g.runs[r]['run_id'] for a,r in ALIASES.items()},'row_conversion':'ALG line includes one header; Gate data_row = line - 1 for these exact CSVs','counts':dict(counts),'reference_count':len(links),'unique_source_rows':len(index),'references':links,'source_rows':index}
def main():
    p=argparse.ArgumentParser();[p.add_argument(x) for x in ('native','prior','gate','alg','out')];a=p.parse_args();b=Bridge(a.native,a.prior,a.gate,a.alg);r=b.build()
    with open(a.out,'x',encoding='utf-8') as f:json.dump(r,f,sort_keys=True,separators=(',',':'));f.write('\n')
    print('PASS',r['counts'],'references',r['reference_count'],'unique source rows',r['unique_source_rows'])
if __name__=='__main__':main()
