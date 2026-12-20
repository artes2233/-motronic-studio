#!/usr/bin/env python3
"""Read-only independent audit of already captured UI-code loopback evidence."""
import argparse, gzip, hashlib, io, json, csv, zipfile
from pathlib import Path

PINS={
 'capture.zip':'2ed28bcd8253102b9eddec176f9307ede41fc5660d22e37fdb98344c36c9fa60',
 'control_response.json':'0955c9df940b84db474b5dfe3eca0571e591ddafd35a24a6f4b20e29f65dd141',
 'experiment_response.json':'2c57548f1d0245ca45430187c443d4fb932fa1043a732189771402bdf10e8d1f',
 'graph_points.json':'fd69f3062ed8a2a38fe84198ca664857e9d358804a2f83110ff83415da074c08',
 'launcher_receipt.json':'b19edc4a91fd5c7656588606104f32573f33946c1448297cb3198635199ad439',
 'selected_event.jsonl':'b26becbefdece02422c19d74869b579114826b2b10fa6c0d186622201599026b',
}
IDS=['job_id','run_id','launcher_nonce']
SHA=lambda b:hashlib.sha256(b).hexdigest()
def need(x,message):
    if not x: raise ValueError(message)

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('proof',type=Path)
    a=p.parse_args()
    raw={k:a.proof.joinpath(k).read_bytes() for k in PINS}
    need(all(SHA(raw[k])==v for k,v in PINS.items()),'proof artifact pin')
    with zipfile.ZipFile(io.BytesIO(raw['capture.zip'])) as z:
        need(z.testzip() is None and len(z.namelist())==len(set(z.namelist())),'capture ZIP CRC or duplicate')
        manifest_bytes=z.read('manifest.json')
        m=json.loads(manifest_bytes)
        f={k:z.read(k) for k in m['files']}
        need(set(z.namelist())==set(f)|{'manifest.json'},'capture member identity')
    need(all(m['files'][k]=={'sha256':SHA(v),'bytes':len(v)} for k,v in f.items()),'capture member digest')
    r=json.loads(raw['launcher_receipt.json'])
    ex=json.loads(raw['experiment_response.json'])
    c=json.loads(raw['control_response.json'])
    need(ex['manifest']==m and ex['manifest_canonical'].encode()==manifest_bytes,'UI receipt manifest bytes')
    need(all(r[k]==ex[k] for k in r) and all(m[k]==r[k] and m[k]!=c[k] for k in IDS) and
         all(c[k]!=r[k] for k in ['manifest_sha256','export_sha256']),'distinct fresh control and treatment')
    need(r['manifest_sha256']==SHA(manifest_bytes) and r['export_sha256']==PINS['capture.zip'],'detached receipt')
    need(c['manifest_sha256']==SHA(c['manifest_canonical'].encode()) and
         c['manifest']==json.loads(c['manifest_canonical']),'control response manifest binding')
    need(m['source_mode']=='FRESH_STOCK_B25_VM' and m['physical_measurement'] is False and m['transport']=='NONE','physical scope')
    need(m['scenario_sha256']==SHA(f['scenario.json']) and m['input_tape_sha256']==SHA(f['input_tape.csv']),'scenario or tape bytes')
    step=next(x for x in m['native_observations']['adc0_step_receipts'] if x['target_tick']>0)
    anchor=step['apply_tick']
    lo=max(0,anchor-50_000)
    hi=min(m['terminal']['terminal_tick'],anchor+200_000)
    pts=json.loads(raw['graph_points.json'])
    evt=json.loads(raw['selected_event.jsonl'])
    member='observed/adc_lifecycle.csv'
    need(all(k==member for k in [evt['source_member'],*(x['source_member'] for x in pts)]),'source member')
    lines=f[member].decode().splitlines()
    hdr=lines[0].split(';')
    source=[]
    for j,x in enumerate(lines[1:],2):
        rrow=dict(zip(hdr,x.split(';')))
        if rrow['kind']=='S' and int(rrow['address_hex'],16)&7==0 and lo<=int(rrow['cycle'])<=hi:
            source.append((j,rrow))
    need(len(pts)==len(source)==31,'all eligible source points in saved plot window')
    for q,(j,row) in zip(pts,source):
        need((q['seq'],q['cycles'],q['value_raw'],q['pc_hex'],q['address_hex'],q['source_line'])==
             (int(row['seq']),int(row['cycle']),int(row['value']),row['pc'],row['address_hex'],j) and
             q['source_member_sha256']==SHA(f[member]) and q['plot_raw']==q['value_raw'] and
             q['adc_channel']==0 and q['pair_atomicity']=='UNKNOWN','plot source row')
    selected=next(x for x in pts if x['seq']==evt['seq'])
    need(all(evt[k]==selected[k] for k in ('seq','cycles','value_raw','pc_hex','source_member','source_line','source_member_sha256')) and
         (evt['seq'],evt['cycles'],evt['value_raw'])==(10840,2711442,681) and all(evt[k]==m[k] for k in IDS) and
         evt['raw']==dict(zip(hdr,lines[evt['source_line']-1].split(';'))),'selected event semantic equality')
    # Compare the actual downloaded event with the original line embedded in the full export.
    with gzip.GzipFile(fileobj=io.BytesIO(f['native_full_export.jsonl.gz'])) as j:
        for seq,row in enumerate(j,1):
            if seq==evt['seq']:break
        else:raise ValueError('missing selected event in sealed export')
    need(row==raw['selected_event.jsonl'],'downloaded event is not byte-identical')
    t=m['terminal'];tt=c['manifest']['terminal']
    need(len(f['input_tape.csv'].splitlines())==t['input_tape_rows']==t['input_events_consumed']==4891 and t['observer_events']==41133 and tt['observer_events']==41141,'distinct counters')
    print(json.dumps({'scope':'EXISTING_UI_CODE_LOOPBACK_EVIDENCE_NO_REEXECUTION','input_pin_check':len(PINS),
      'zip_entries':len(f)+1,'complete_plot_window':{'from':lo,'to':hi,'direct_raw_points':len(pts)},
      'seq':evt['seq'],'model_tick':evt['cycles'],'raw_value':evt['value_raw'],'sample_channel':int(evt['address_hex'],16)&7,
      'plot_row_matches_original_csv_and_export':True,'zip_and_detached_receipt_match':True,
      'control':{'input':tt['input_tape_rows'],'observer':tt['observer_events']},
      'treatment':{'input':t['input_tape_rows'],'observer':t['observer_events']},
      'capture_sha256':PINS['capture.zip']},sort_keys=True,indent=2))

if __name__=='__main__':main()
