#!/usr/bin/env python3
"""Check merged UI's existing RAW719 export and isolate evidence for the 619 run."""
import argparse, gzip, hashlib, io, json, zipfile
from pathlib import Path

PINS={'capture_raw719.zip':'6790da4e46b1757fb33d813c126a4ba96e15214c0c3bc4b3a37295e35449161c',
 'launcher_receipt_raw719.json':'a36163d2c244bc0f8c3c29f33e491a4f1bec40b328fd3ad44d3670b42de5627d',
 'run_summaries.json':'a1017e73cffcc095e3a72f10526c8851432b5dc71227c4e1224bcd3bebdbac37',
 'selected_event_raw719.jsonl':'70639ef1f88c6b0e898e761bfae31bcda12046127d1eb8421399d5df4774f6c8',
 'synthetic_manifest.json':'781f9761ac1d21ac51063fb4381ee7e44a8667edb2218ab64599b684755a93fc'}
def sha(b):return hashlib.sha256(b).hexdigest()
def need(ok,msg):
    if not ok:raise ValueError(msg)
def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('proof',type=Path);a=p.parse_args()
    raw={k:a.proof.joinpath(k).read_bytes() for k in PINS}
    need(all(sha(v)==PINS[k] for k,v in raw.items()),'proof pin')
    r=json.loads(raw['launcher_receipt_raw719.json'])
    f,s=json.loads(raw['run_summaries.json'])
    e=json.loads(raw['selected_event_raw719.jsonl'])
    draft=json.loads(raw['synthetic_manifest.json'])
    need(s['receipt']==r and all(r[k]!=f['receipt'][k] for k in
         ['run_id','job_id','launcher_nonce','manifest_sha256','export_sha256']) and
         f['scenario_sha256']!=s['scenario_sha256'] and f['input_tape_sha256']!=s['input_tape_sha256'],'distinct runs')
    pa,pb=f['matched_point'],s['matched_point']
    need((pa['seq'],pa['cycles'],pa['value_raw'])==(10840,2711442,619) and
         (pb['seq'],pb['cycles'],pb['value_raw'])==(10840,2711442,719),'non-interchangeable records')
    with zipfile.ZipFile(io.BytesIO(raw['capture_raw719.zip'])) as z:
        need(z.testzip() is None and len(z.namelist())==len(set(z.namelist())),'zip CRC or duplicate')
        mb=z.read('manifest.json');m=json.loads(mb)
        need(r['export_sha256']==PINS['capture_raw719.zip'] and r['manifest_sha256']==sha(mb),'detached receipt')
        need({k:m[k] for k in ('job_id','run_id','launcher_nonce')}=={k:r[k] for k in ('job_id','run_id','launcher_nonce')},'run scope')
        need(set(z.namelist())==set(m['files'])|{'manifest.json'} and
             all(sha(z.read(k))==v['sha256'] and z.getinfo(k).file_size==v['bytes'] for k,v in m['files'].items()),'entire member manifest')
        source=z.read(e['source_member'])
        need(sha(source)==e['source_member_sha256'],'exact byte source')
        lines=source.decode().splitlines()
        row=dict(zip(lines[0].split(';'),lines[e['source_line']-1].split(';')))
        need(row==e['raw'] and all(e[k]==pb[k] for k in ('source_line','source_member_sha256','seq','cycles','value_raw')),'detail/point/pinned source')
        with gzip.GzipFile(fileobj=io.BytesIO(z.read('native_full_export.jsonl.gz'))) as gz:
            for n, ln in enumerate(gz,1):
                if n==e['seq']:break
            else:raise ValueError('detail missing')
        need(ln==raw['selected_event_raw719.jsonl'],'event download differs')
        need(m['terminal']==s['terminal'] and m['transport']=='NONE' and m['physical_measurement'] is False,'manifest terminal or boundary')
        tape=z.read('input_tape.csv')
        need(sha(tape)==s['input_tape_sha256'] and len(tape.splitlines())==4891==s['terminal']['input_tape_rows'] and
             b'2711359;ADC;0;719\n' in tape,'frozen tape')
        need(s['terminal']['observer_events']==41131 and s['terminal']['terminal_tick']==10123466,'true count')
    need(draft['synthetic'] is True and draft['target']=='host-only' and draft['base_sha256']!=m['rom_sha256'] and
         len(draft['changes'])==1 and draft['changes'][0]['old_hex']=='09' and draft['changes'][0]['new_hex']=='ff','synthetic isolated')
    print(json.dumps({'scope':'MERGED_EXISTING_LOOPBACK_PROOF_NO_REEXECUTION',
        'capture_sha256':PINS['capture_raw719.zip'],'RAW719_verified':{'seq':e['seq'],'cycle':e['cycles'],'raw':e['value_raw'],
           'input_events':4891,'observer_events':41131,'trace_rows':634,'terminal':10123466},
        'RAW619_separate_run_reported_only_no_capture_in_proof':{'seq':pa['seq'],'cycle':pa['cycles'],'raw':pa['value_raw'],
           'input_events':4891,'observer_events':f['terminal']['observer_events']},
        'synthetic_export_separate_from_rom':True},indent=2))
if __name__=='__main__':main()
