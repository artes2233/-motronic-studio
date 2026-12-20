#!/usr/bin/env python3
"""Independently audit launcher export integrity. Does not attest to launch freshness."""
import argparse, gzip, hashlib, io, json, re, sys, tempfile, zipfile
from pathlib import Path, PurePosixPath

FILE_MAX = 64 * 1024 * 1024
ZIP_MAX = 32 * 1024 * 1024
LOG_MAX = 256 * 1024 * 1024
ARCH_SCHEMA = 'motronic405-fresh-receipt.v1'
IDENTITY = ('job_id','run_id','launcher_nonce')
MEMBERS = ('observed/adc_lifecycle.csv','observed/adc_ram_access.csv','observed/adc_result_reads.csv')
WORKER = 'observed/summary.txt'
TRACE = 'observed/trace.csv'
LIFECYCLE = 'native_full_export.jsonl.gz'
JOURNAL_META = 'native_full_summary.json'
MANIFEST = 'manifest.json'
TAPE = 'input_tape.csv'
VALID_SEQ = r'[0-9a-f]{64}'

class Reject(ValueError):
    pass

def need(ok, error):
    if not ok:
        raise Reject(error)

def sha(b):
    return hashlib.sha256(b).hexdigest()

def js(b):
    def pairs(t):
        obj = {}
        for k,v in t:
            need(k not in obj, 'duplicate json key')
            obj[k]=v
        return obj
    return json.loads(b,object_pairs_hook=pairs,parse_constant=lambda _ : need(False,'nonfinite json'))

def dump(o):
    return (json.dumps(o,sort_keys=True,separators=(',',':'),ensure_ascii=False)+'\n').encode()

def pack(members):
    f=io.BytesIO()
    with zipfile.ZipFile(f,'w',compression=zipfile.ZIP_DEFLATED,compresslevel=3) as z:
        for k,v in members.items():
            zi=zipfile.ZipInfo(k,(2026,12,17,0,0,0))
            zi.compress_type=zipfile.ZIP_DEFLATED
            z.writestr(zi,v,compresslevel=3)
    return f.getvalue()

def unpack(content):
    need(type(content) is bytes and 0<len(content)<=ZIP_MAX,'zip size')
    with zipfile.ZipFile(io.BytesIO(content)) as z:
        info=z.infolist()
        names=set()
        need(0<len(info)<=64 and sum(x.file_size for x in info)<=64*1024*1024,'zip envelope')
        for i in info:
            name=i.filename
            p=PurePosixPath(name)
            need(name not in names and not p.is_absolute() and '..' not in p.parts and '\\' not in name and
                 not i.is_dir() and i.file_size<=FILE_MAX and
                 (i.external_attr>>16)&0o170000!=0o120000, 'unsafe zip member')
            names.add(name)
        return {n:z.read(n) for n in sorted(names)}

def manifest_files(m):
    obj=m['files']
    if isinstance(obj,list):
        rows=[(v['path'] if 'path' in v else v['name'],v) for v in obj]
        need(len({k for k,_ in rows})==len(rows),'duplicate file manifest')
        return dict(rows)
    need(type(obj) is dict,'wrong file manifest')
    return obj

def manifest_terminal(m):
    return m['terminal']

def normal_worker(bs):
    w={}
    for token in bs.decode('ascii').strip().split():
        k,v=token.split('=',1)
        need(k not in w,'duplicate worker key')
        w[k]=v
    return w

def jsonl_iter(content):
    count=0
    with gzip.GzipFile(fileobj=io.BytesIO(content)) as g:
        while (line:=g.readline(4097)):
            count+=len(line)
            need(len(line)<=4096 and line.endswith(b'\n') and count<=LOG_MAX, 'jsonl stream bound')
            yield line

def positive_hashes(content, mraw, ledger, opening):
    # Authority comes ONLY from the separately retained local supervisor result.
    # Never read this ledger from the ZIP or from an import request. The operator chooses
    # the trusted diagnostic file explicitly; the guard does not authenticate loose JSON.
    if opening=='reopen':
        need(ledger is None,'a reopened ZIP must not be promoted by a supplied receipt')
        return
    need(type(ledger) is dict and ledger.get('schema')==ARCH_SCHEMA,'missing supervisor receipt')
    need(all(type(ledger.get(k)) is str and ledger[k] for k in IDENTITY),'bad supervisor job identity')
    need(hmac_eq(ledger.get('export_sha256'),sha(content)),'SUPERVISOR_EXPORT_DIGEST')
    need(hmac_eq(ledger.get('manifest_sha256'),sha(mraw)),'SUPERVISOR_MANIFEST_DIGEST')

def hmac_eq(a,b):
    import hmac
    return type(a) is str and re.fullmatch(VALID_SEQ,a) is not None and hmac.compare_digest(a,b)

def verify(content, ledger=None, *, opening='supervised'):
    need(opening in ('supervised','reopen'),'unknown receipt role')
    if opening=='supervised':
        need(isinstance(ledger,dict),'missing supervisor receipt')
        need(hmac_eq(ledger.get('export_sha256'),sha(content)),'SUPERVISOR_EXPORT_DIGEST')
    files=unpack(content)
    mraw=files[MANIFEST]
    positive_hashes(content,mraw,ledger,opening)
    m=js(mraw)
    if opening=='supervised':
        need(all(m.get(k)==ledger.get(k) for k in IDENTITY),'SUPERVISOR_JOB_IDENTITY')
    idx=manifest_files(m)
    need(set(files)-{MANIFEST}==set(idx),'manifest member enumeration')
    for k,p in idx.items():
        need(type(p['bytes']) is int and p['bytes']==len(files[k]) and hmac_eq(p['sha256'],sha(files[k])),'member digest '+k)
    t=manifest_terminal(m)
    w=normal_worker(files[WORKER])
    tape=len(files[TAPE].splitlines())
    real_used,real_sched=map(int,w['events'].split('/'))
    need(type(t['input_events_consumed']) is int and type(t['input_tape_rows']) is int and
         t['input_events_consumed']==real_used==real_sched==t['input_tape_rows']==tape,'INPUT_COUNTER_MISMATCH')
    trace=files[TRACE].splitlines()
    cols=trace[0].decode('ascii').split(';')
    last=trace[-1].decode('ascii').split(';')
    need(w['status']=='complete' and int(w['model_cycles'])==t['terminal_tick']==int(last[cols.index('cycles')])
         and int(w['steps'])==int(last[cols.index('step')]) and len(trace)-1==t['trace_rows']
         and t['terminal_tick']>=t['requested_horizon']
         and t['terminal_tick']-t['requested_horizon']==t['overshoot_ticks'],'WORKER_TERMINAL')
    src={k:files[k].splitlines() for k in MEMBERS}
    keys=['seq','cycle','pc','kind','address_hex','value','aux']
    header=';'.join(keys).encode()
    need(all(s[0]==header for s in src.values()),'observer header')
    seen=set()
    count, prev_tick=0,-1
    plain=hashlib.sha256()
    for line in jsonl_iter(files[LIFECYCLE]):
        plain.update(line)
        e=js(line)
        count+=1
        need(type(e['seq']) is int and e['seq']==count and count<=500000 and type(e['cycles']) is int
             and prev_tick<=e['cycles']<=t['terminal_tick'],'observer ordering')
        prev_tick=e['cycles']
        k, i=e['source_member'],e['source_line']
        prev=(k,i)
        need(k in src and type(i) is int and 2<=i<=len(src[k]) and prev not in seen,'observer membership')
        seen.add(prev)
        detail=dict(zip(keys,src[k][i-1].decode('ascii').split(';')))
        need(detail==e['raw'] and detail['value']==str(e['value_raw']) and
             detail['seq']==str(e['seq']) and detail['cycle']==str(e['cycles']),'SOURCE_ROW_MISMATCH')
        need(all(e.get(j)==m.get(j) for j in IDENTITY),'observer run identity')
    s=js(files[JOURNAL_META])
    need(count==sum(len(x)-1 for x in src.values())==t['observer_events']==s['events'],'OBSERVER_COUNTER_MISMATCH')
    need(s.get('jsonl_sha256')==plain.hexdigest() and s.get('gzip_sha256')==sha(files[LIFECYCLE]),'LOG_HASH_MISMATCH')
    return {'status':'ARCHIVE_REOPENED' if opening=='reopen' else 'MATCHES_SEPARATELY_SUPPLIED_RECEIPT',
            'actual_vm_freshness_attested_by_this_audit':False,'input_events_consumed':real_used,
            'observer_events':count,'trace_rows':len(trace)-1,'terminal_tick':t['terminal_tick']}

def receipt(content, template=None):
    # Test helper only: simulates freshly recomputed (UNTRUSTED) claimed receipt.
    fs=unpack(content); m=js(fs[MANIFEST])
    return dict(template or {},schema=ARCH_SCHEMA,**{k:m[k] for k in IDENTITY},
                manifest_sha256=sha(fs[MANIFEST]),export_sha256=sha(content))

def repack(fs,m):
    for name,p in manifest_files(m).items():
        p['bytes']=len(fs[name]);p['sha256']=sha(fs[name])
    fs[MANIFEST]=dump(m)
    return pack(fs)

def mutate_raw(original):
    fs=unpack(original);m=js(fs[MANIFEST]); summ=js(fs[JOURNAL_META])
    out=io.BytesIO(); changed=None; plain=hashlib.sha256()
    with gzip.GzipFile(fileobj=out,mode='wb',mtime=0) as g:
        for line in jsonl_iter(fs[LIFECYCLE]):
            if changed is None:
                r=js(line)
                value=r.get('value_raw')
                if r.get('native_kind')=='R' and type(value) is int and 0<=value<256:
                    r['value_raw']=value^1
                    r['raw']['value']=str(r['value_raw'])
                    changed=(r['seq'],value,r['value_raw'])
                    line=dump(r)
            g.write(line); plain.update(line)
    need(changed is not None,'no mutable ADC read in fixture')
    fs[LIFECYCLE]=out.getvalue()
    summ['jsonl_sha256']=plain.hexdigest();summ['gzip_sha256']=sha(fs[LIFECYCLE])
    fs[JOURNAL_META]=dump(summ)
    return repack(fs,m),changed

def mutate_count(original):
    fs=unpack(original);m=js(fs[MANIFEST]);t=manifest_terminal(m)
    need(t['input_events_consumed']!=t['observer_events'],'fixture cannot distinguish counters')
    t['input_events_consumed']=t['observer_events']
    return repack(fs,m)

def negative(call, message):
    try:
        call()
    except (Reject, ValueError) as ex:
        need(message in str(ex),'rejected for the wrong reason: '+str(ex))
        return str(ex)
    raise Reject('MUTATION_ACCEPTED '+message)

def exercise(raw,trusted):
    ok=verify(raw,trusted)
    changed,what=mutate_raw(raw)
    need(manifest_terminal(js(unpack(raw)[MANIFEST]))==manifest_terminal(js(unpack(changed)[MANIFEST])),'terminal changed')
    c=mutate_count(raw)
    return {'positive':ok,
            'raw_change':dict(seq=what[0],old=what[1],new=what[2],terminal_unchanged=True,
                 separately_trusted_sha=negative(lambda: verify(changed,trusted),'SUPERVISOR_EXPORT_DIGEST'),
                 simulated_replaced_receipt=negative(lambda:verify(changed,receipt(changed)),'SOURCE_ROW_MISMATCH')),
            'relabel_input_counter':negative(lambda:verify(c,receipt(c)),'INPUT_COUNTER_MISMATCH'),
            'offline_reopen':verify(raw,opening='reopen')}

def fixture():
    # Small purely synthetic control for the harness; no ROM, worker or emulator.
    m={'schema':'TEST_ONLY','job_id':'unit-job','run_id':'unit-run','launcher_nonce':'unit-nonce',
       'terminal':{'input_tape_rows':2,'input_events_consumed':2,'observer_events':4,'trace_rows':2,
                   'terminal_tick':2000014,'requested_horizon':2000000,'overshoot_ticks':14},'files':{}}
    keys=['seq','cycle','pc','kind','address_hex','value','aux']
    header=';'.join(keys)+'\n'
    rows=[(1,0,'2080','Z','2',32752,0,0),(2,12345,'dae1','A','0',333,12345,0),
          (3,12400,'da4e','S','8',333,0,0),(4,12800,'dabb','R','3',83,0,2)]
    csvs=[[header] for _ in MEMBERS]; journal=[]
    for seq,t,pc,k,a,v,aux,src in rows:
        csvs[src].append(';'.join(map(str,(seq,t,pc,k,a,v,aux)))+'\n')
        raw=dict(zip(keys,map(str,(seq,t,pc,k,a,v,aux))))
        journal.append(dump(dict(seq=seq,cycles=t,native_kind=k,value_raw=v,source_member=MEMBERS[src],
                     source_line=len(csvs[src]),raw=raw,**{key:m[key] for key in IDENTITY})))
    plain=b''.join(journal); g=gzip.compress(plain,mtime=0)
    files={k:''.join(v).encode() for k,v in zip(MEMBERS,csvs)}
    files.update({TRACE:b'step;cycles;pc_hex\n0;0;2080\n123;2000014;dabb\n',
       WORKER:b'status=complete steps=123 model_cycles=2000014 events=2/2\n',
       TAPE:b'0;BOARD;0;32\n12345;ADC;0;333\n',
       LIFECYCLE:g,JOURNAL_META:dump({'events':4,'jsonl_sha256':sha(plain),'gzip_sha256':sha(g)})})
    m['files']={k:{} for k in files}
    return repack(files,m)

def test_bridge(bridge, digest, raw, trusted, work):
    # The approved, separately hash-pinned app module, in verification-only mode.
    import importlib
    need(hmac_eq(digest,sha(bridge.read_bytes())) and bridge.name=='fresh_bridge.py','bridge source pin')
    sys.path.insert(0,str(bridge.parent))
    prod=importlib.import_module('fresh_bridge')
    need(Path(prod.__file__).resolve()==bridge.resolve(),'bridge module identity')
    def call(d, r, name):
        p=work/name
        with p.open('xb') as f:f.write(d)
        return prod.verify_bundle(p, r)
    def refuse(d, r, name):
        try: call(d,r,name)
        except ValueError as ex:return str(ex)
        raise Reject('production accepted '+name)
    now=call(raw,trusted,'exact.zip')
    need(now.get('status')=='VERIFIED_HOST_ARCHIVE_REOPENED' and now.get('fresh_run') is False,
         'production falsely declares replay as new run')
    mismatched=dict(trusted,run_id='run-'+('0'*32 if trusted['run_id']!='run-'+'0'*32 else '1'*32))
    mismatch=refuse(raw,mismatched,'unchanged-wrong-run.zip')
    a, _=mutate_raw(raw)
    c=mutate_count(raw)
    return {'positive':{'status':now['status'],'fresh_run':now['fresh_run'],'terminal':now['terminal']},
            'wrong_run_id_with_same_bytes':mismatch,
            'rehashed_raw_with_original_supervisor':refuse(a,trusted,'mutated-truth.zip'),
            'rehashed_raw_with_fake_receipt':refuse(a,receipt(a),'mutated-untrusted.zip'),
            'input_counter_with_fake_receipt':refuse(c,receipt(c),'bad-counter.zip')}

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--export',type=Path)
    p.add_argument('--trusted-launcher-receipt',type=Path)
    p.add_argument('--self-test',action='store_true')
    p.add_argument('--negative-dir',type=Path,help='optional new dir for mutation copies, original remains unchanged')
    p.add_argument('--bridge',type=Path)
    p.add_argument('--bridge-sha')
    a=p.parse_args()
    need(a.self_test != bool(a.export),'select fixture or real paired inputs')
    need(a.self_test or a.trusted_launcher_receipt,'select detached launcher receipt')
    raw=fixture() if a.self_test else a.export.read_bytes()
    r=receipt(raw) if a.self_test else js(a.trusted_launcher_receipt.read_bytes())
    result=exercise(raw,r)
    result['scope']='SYNTHETIC_GATE_TEST_ONLY' if a.self_test else 'READ_ONLY_RUNNER_EXPORT_AUDIT'
    if a.bridge:
        need(not a.self_test and a.bridge_sha,'production checks need reviewed bridge SHA and actual export')
        with tempfile.TemporaryDirectory(prefix='proof-only-405-',dir=Path.cwd()) as d:
            result['production_verify_bundle']=test_bridge(a.bridge,a.bridge_sha,raw,r,Path(d))
    if a.negative_dir:
        a.negative_dir.mkdir(exist_ok=False)
        for name,variant in [('raw-rehashed',mutate_raw(raw)[0]),('counter-relabel',mutate_count(raw))]:
            (a.negative_dir/(name+'.zip')).write_bytes(variant)
            (a.negative_dir/(name+'.untrusted-example.json')).write_bytes(dump(receipt(variant)))
    print(json.dumps(result,sort_keys=True,indent=2))
if __name__=='__main__': main()
