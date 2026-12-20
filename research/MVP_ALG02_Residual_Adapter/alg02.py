"""Read-only evidence adapter for exact accepted MVP-02 archive; no ECU or VM invocation."""
import argparse,csv,hashlib,io,json,zipfile
from pathlib import Path
PIN='500f7b7acfc50fabc7f4dc3598d88916b7b283607549f53f3689fd10f55dff30'
def sha(b): return hashlib.sha256(b).hexdigest()
def require(ok,msg):
    if not ok: raise ValueError(msg)
def load(path):
    raw=Path(path).read_bytes(); require(sha(raw)==PIN,'unaccepted input SHA')
    with zipfile.ZipFile(io.BytesIO(raw)) as z:
        require(z.testzip() is None,'CRC'); require(len(z.namelist())==len(set(z.namelist())),'duplicate member')
        manifest={n.removeprefix('./'):h for h,n in (line.split(maxsplit=1) for line in z.read('SHA256SUMS').decode().splitlines())}
        require(len(manifest)==30,'manifest count')
        for n,h in manifest.items(): require(sha(z.read(n))==h,'member SHA '+n)
        def rows(r,f):
            n=f'{r}/{f}.csv'; b=z.read(n); out=list(csv.DictReader(io.StringIO(b.decode()),delimiter=';'))
            require(all(None not in x and None not in x.values() for x in out),'malformed CSV '+n)
            return out
        audit=json.loads(z.read('audit.json'))
        return {r:{f:rows(r,f) for f in ('trace','maps','exchange')} for r in ('base','aba')},manifest,audit

def suffix(a,b,pred):
    n=0
    for x,y in zip(reversed(a),reversed(b)):
        if not pred(x,y):break
        n+=1
    return n

def analyze(path):
    d,manifest,audit=load(path); a,b=(d[r]['trace'] for r in ('base','aba'))
    fields=[k for k in a[0] if k not in ('step','cycles','pc_hex','timer2')];require(len(a)==len(b)==2250,'trace count')
    def witness(r,f,row):
        return {'run':r,'source':f'{r}/{f}.csv','source_sha256':manifest[f'{r}/{f}.csv'],'row':row,'pc_kind':'observer' if f=='trace' else 'post_instruction_observation' if f=='maps' else 'not_recorded','last_change':'UNKNOWN'}
    final={k:{r:int(d[r]['trace'][-1][k]) for r in d} for k in fields}
    maps={}
    for kind in ('table_read_f8c4','filter_store_4528','base_map_q8_8'):
        x,y=([z for z in d[r]['maps'] if z['kind']==kind] for r in d)
        n=suffix(x,y,lambda u,v:all(u[k]==v[k] for k in u if k!='cycle'))
        maps[kind]={'counts':[len(x),len(y)],'equal_payload_suffix':n,'pairing':'reverse ordinal within kind; not simultaneous or causal','suffix_first':[witness(r,'maps',z[-n]) for r,z in zip(d,(x,y))] if n else [],'last':[witness(r,'maps',z[-1]) for r,z in zip(d,(x,y))]}
    frames={}
    for r in d:
        f=[z for z in d[r]['exchange'] if z['length']=='5']; require(len(f)==445,'frame count')
        for z in f:
            data=bytes.fromhex(z['data_hex']); require(len(data)==5 and int.from_bytes(data[3:5],'little')==int(z['word_le_raw'])==int(z['ram44d8']),'frame mismatch')
        frames[r]=f
    x,y=frames.values();delta=final['44D8']['aba']-final['44D8']['base'];n=suffix(x,y,lambda u,v:u['data_hex'][:6]==v['data_hex'][:6] and int(v['word_le_raw'])-int(u['word_le_raw'])==delta)
    stable={}
    for r in d:
        t=d[r]['trace'];stable[r]={}
        for k in ('44D8','44DE','4114','4526','4528','46CE','4006','D2','R8C','44CE'):
            s=next((i for i,z in enumerate(reversed(t)) if z[k]!=t[-1][k]),len(t)); stable[r][k]={'raw':int(t[-1][k]),'suffix_rows':s,'first_observed_tick':int(t[-s]['cycles']),'pc':t[-s]['pc_hex'],'last_change':'UNKNOWN'}
    return {'schema':'motronic.p04.residual.v1','task_id':'MVP-ALG-02-residual','input_sha256':PIN,'rom_sha256':audit['rom_sha256'],'mask_sha256':audit['mask_sha256'],'runner_sha256':audit['linux_runner_sha256'],'scope':'VERIFIED_HOST archived VM observations; no new execution','final':final,'final_witness':[witness(r,'trace',d[r]['trace'][-1]) for r in d],'maps':maps,'frames':{'count_each':445,'delta_raw':delta,'same_header_constant_delta_suffix':n,'pairing':'reverse ordinal, equal first three bytes; not simultaneous','suffix_first':[witness(r,'exchange',z[-n]) for r,z in zip(d,(x,y))] if n else [],'last':[witness(r,'exchange',z[-1]) for r,z in zip(d,(x,y))]},'stable_suffix':stable,'missing_producer_operands':['4112','4116','411A','44E2','44EA','actual 44D8 producer operand trace'],'cause':'UNKNOWN','physical_units':'UNKNOWN'}
if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('archive'); args=p.parse_args();print(json.dumps(analyze(args.archive),indent=2,sort_keys=True))
