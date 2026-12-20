#!/usr/bin/env python3
"""Verify fixed lesson boundaries and already recorded capture. Never launches a VM."""
import argparse, collections, copy, csv, datetime, hashlib, importlib, io, json, re, sys, zipfile
from pathlib import Path

def need(ok, why):
    if not ok:raise AssertionError(why)
def sha(b):return hashlib.sha256(b).hexdigest()
def pins(p,d):
    b=p.read_bytes();need(sha(b)==d,'UNTRUSTED_INPUT '+p.name);return b
def make_request():
    return {'schema':'motronic405-f20a-lesson-request.v1','profile':'B25_7951_F20A_CALL33_VM_ONLY',
            'map_id':'F20A','row_index':2,'column_index':3,'expected_old_raw':85,'new_raw':86,'request_nonce':'1'*32}
def boundary(module):
    V=module
    fixed=make_request()
    need(V.validate_request(fixed)==fixed,'unmodified allowlisted shape')
    test=V.Lesson.__new__(V.Lesson)
    ids={'job_id':'f20ajob-'+'1'*32,'run_id':'f20arun-'+'2'*32,'launcher_nonce':'3'*48}
    test.used={fixed['request_nonce']}
    def must_not_start(*args,**kwargs):raise AssertionError('invalid request reached an effect boundary')
    test.ensure_inputs=must_not_start
    test.close=must_not_start
    V.subprocess.Popen=must_not_start
    test.current=type('FixtureActive',(),{'ids':ids})()
    result={}
    def reject(label,fn,prefix):
        try:fn()
        except ValueError as e:
            need(prefix in str(e),'unexpected rejection '+str(e));result[label]=str(e)
        else:raise AssertionError('accepted '+label)
    for k,v in {'address':0xf22c,'scenario':{'rpm':1800},'input_tape':'raw','path':'off-scope','mode':'one_cell',
        'row_index':True,'column_index':4,'new_raw':87,'expected_old_raw':84,'profile':'CFAF','map_id':'F838',
        'request_nonce':'1'*31+'A'}.items():
        reject('reject_'+k,lambda: test.run({**fixed, k:v}), 'LESSON_BAD_REQUEST_NONCE' if k=='request_nonce' else 'LESSON_EXACT_ALLOWED_REQUEST_REQUIRED')
    reject('replay_nonce',lambda: test.run(fixed),'LESSON_REQUEST_REPLAY')
    reject('wrong_replay_role',lambda: test.request('graph',{'job_id':'job-'+'1'*32,**{k:v for k,v in ids.items() if k!='job_id'}}),'LESSON_EXACT_IDS_REQUIRED')
    reject('stale_graph',lambda: test.request('graph',{**ids,'run_id':'f20arun-'+'9'*32}),'LESSON_STALE_OR_FOREIGN_RUN')
    reject('stale_release',lambda: test.request('release',{**ids,'run_id':'f20arun-'+'9'*32}),'LESSON_STALE_OR_FOREIGN_RUN')
    reject('duplicate_request_key',lambda:V.parse(b'{"map_id":"F20A","map_id":"F838"}'),'DUPLICATE_JSON')
    return {'expected_fixed_request_accepted_by_schema_only':True,
            'side_effect_free_rejections':result,'count':len(result),'worker_spawn_replaced_by_fail_closed_sentinel':True}

def check_capture(V,zip_path,receipt_path,receipt_sha,assets,rom,mask):
    r=json.loads(pins(receipt_path,receipt_sha))
    raw=pins(zip_path,r['export_sha256'])
    with zipfile.ZipFile(io.BytesIO(raw)) as z:
        members=z.namelist()
        need(len(members)==len(set(members)) and z.testzip() is None,'capture CRC or duplicate')
        need(all(not n.lower().endswith(('.bin','.rom','.exe')) and ('/' not in n or n.startswith('observed/')) for n in members),'unexpected executable payload')
        mb,gb=z.read('manifest.json'),z.read('graph.json')
        need((sha(mb),sha(gb))==(r['manifest_sha256'],r['graph_sha256']),'manifest/graph detached hash')
        m,g=json.loads(mb),json.loads(gb)
        by={n:z.read(n) for n in members if n!='manifest.json'}
    need(set(by)==set(m['files']) and all({'bytes':len(v),'sha256':sha(v)}==m['files'][k] for k,v in by.items()),'exact member manifest')
    need(m['physical_measurement'] is False and g['physical_measurement'] is False and m['transport']=='NONE' and
         m['export_contains_rom'] is False and m['original_files_verified_unchanged_after'] is True and
         m['whole_state_rollback'] is False and g['whole_state_rollback'] is False,'OFFLINE_ONLY_SCOPE')
    need(m['pins']['rom_sha256']==sha(rom.read_bytes())==V.ROM_SHA and m['pins']['mask_sha256']==sha(mask.read_bytes())==V.MASK_SHA,
         'different original ROM or mask')
    req=json.loads(by['request.json'])
    f=make_request();f['request_nonce']=r['request_nonce']
    need(req==f and req==m['request'] and m['request_sha256']==sha(by['request.json']),'fixed transaction only')
    proc=m['process']
    need(proc['exit']==0 and proc['pid']>0 and
         datetime.datetime.fromisoformat(proc['start_utc'])<datetime.datetime.fromisoformat(proc['end_utc']) and
         proc['stdout_sha256']==sha(by['worker.stdout']) and by['worker.stdout']==by['observed/summary.txt'],'recorded process')
    need(g['time_basis']=='MODEL_CYCLES' and g['plot_policy']=='TWO_SEPARATE_RUN_LANES; NO_INTERPOLATION; NO_CROSS_RUN_JOIN','plot scope')
    A,B=g['lanes']
    need(A['lane_id']!=B['lane_id']==r['run_id'] and A['role']==V.OLD_MODE and B['role']==V.MODE and not A['markers'] and len(B['markers'])==2,
         'separate archived control and new treatment')
    need(A['qualification_zip_sha256']==V.PROOF_SHA and
         A['qualification_receipt_sha256']==V.ARCHIVE_RECEIPT_SHA,'archived control provenance')
    wb=dict(zip(('cell','q8','4663','44cc','fallback','r8c'),([86,86,85,85],[22688,22456],[88],[519],[519],[519])))
    wa=dict(zip(wb,([85,85,85,85],[22456,22456],[87],[515],[515],[515])))
    def values(l):
        return {k:[x['raw'] for x in a] for k,a in l['series'].items()}
    need(values(A)==wa and values(B)==wb,'lesson RAW lane values')
    should=[(85,86,1,'APPLY_PRIVATE_VM'),(86,85,0,'RESTORE_PRIVATE_VM')]
    need([(x['before_raw'],x['after_raw'],x['rom_delta_bytes'],x['role']) for x in B['markers']]==should,'one temporary cell then restore')
    point_count=0
    for lane in [A,B]:
        for q in [*lane['markers'],*[x for a in lane['series'].values() for x in a]]:
            path=q['source_member']
            data=by[path] if lane is B else (assets/'archived_control'/Path(path).name).read_bytes()
            need(sha(data)==q['source_sha256'],'merging wrong row source')
            reader=list(csv.DictReader(io.StringIO(data.decode()),delimiter=';'))
            need(reader[q['source_line']-2]==q['native_row'],'graph node not exact source row')
            if 'partner_source_line' in q:
                need(reader[q['partner_source_line']-2]==q['partner_native_row'] and q['pair_atomicity']=='UNKNOWN','pair is not atomic')
            point_count+=1
    back=V.verify_bundle(zip_path,r,rom,mask,assets)
    need(back['status']=='VERIFIED_HOST_F20A_LESSON_ARCHIVE_REOPENED' and back['new_run'] is False and
         back['whole_state_rollback'] is False,'reopen must not become live')
    return {'scope':'EXISTING_FIXED_LESSON_CAPTURE_READ_ONLY','receipt_and_all_members_verified':len(members),
      'source_point_crosscheck_count':point_count,'separate_lanes':{'archived_control':wa,'existing_fresh_qualified_lesson':wb},
      'exit_verified':proc['exit'],'reopen_status':back['status'],'whole_state_rollback':False,'export_sha256':r['export_sha256']}

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('module',type=Path);p.add_argument('--module-sha',required=True)
    p.add_argument('--zip',type=Path);p.add_argument('--receipt',type=Path);p.add_argument('--receipt-sha')
    p.add_argument('--rom',type=Path);p.add_argument('--mask',type=Path);p.add_argument('--assets',type=Path)
    a=p.parse_args();m=a.module.resolve()
    pins(m,a.module_sha)
    sys.path.insert(0,str(m.parent))
    need(m.name=='f20a_lesson.py','exact module role')
    v=importlib.import_module('f20a_lesson')
    need(Path(v.__file__).resolve()==m,'loaded module source identity')
    result={'scope':'FIXED_LESSON_API_NO_NETWORK_OR_VM_RUN_BY_AUDITOR','module_sha256':a.module_sha,'gates':boundary(v)}
    if a.zip:
        need(all((a.receipt,a.receipt_sha,a.rom,a.mask,a.assets)),'separately supplied trusted receipt and assets required')
        result['capture']=check_capture(v,a.zip,a.receipt,a.receipt_sha,a.assets,a.rom,a.mask)
    print(json.dumps(result,sort_keys=True,indent=2))
if __name__=='__main__':main()
