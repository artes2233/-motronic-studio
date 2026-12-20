#!/usr/bin/env python3
"""Check bounded, published evidence only; no VM or network."""
import copy
import csv
import hashlib
import json
from pathlib import Path
import sys

ROM='57302f5be00760fae50a1a4e033a19ba7206b0709201f44d5e21f086f4536822'
MASK='5923ed1baf97bf52dcd9b01f62e9414239412af846ad310ae63c539a473e61b8'
GUARD='32fe6322fa9334ad9fe117cab1f721e75191071da6f940bd2184fd3ff50b0db3'
CPP='c65c2a650b5d193f539838c101e879e547554c2bcdbda1ed03764c5184af1461'
NAMES=('held_zero','starts_rotating')
ORDER = ('STATUS_MOTORDREHZAHL','STATUS_MOTORTEMPERATUR','STATUS_AN_LUFTTEMPERATUR',
         'STATUS_LMM_VOLT','STATUS_DKP_VOLT','STATUS_UBATT','STATUS_ZUENDWINKEL','STATUS_L_SONDE')
ANALOG=(112,0,695,194,728,240)
FX={1:ANALOG[5],2:ANALOG[4],3:ANALOG[0],4:ANALOG[1],5:ANALOG[2],7:ANALOG[3]}
ID=bytes.fromhex('0d01f63530343030323136323003')
sha=lambda b:hashlib.sha256(b).hexdigest()

def test(ok,label):
    if not ok:
        raise ValueError(label)

def validate(doc, native, streams):
    pins=doc['input_file_sha256']
    test(pins['7951.bin']==ROM and pins['mask.bin']==MASK and pins['guard_offline.py']==GUARD and
         pins['stock_405_model_host_bounded127.cpp']==CPP and doc['inputs_unchanged_after'] and
         doc['guarded_offline'],'PINS')
    before={}
    rpms={}
    for name in NAMES:
        rotating=name==NAMES[1]
        c=doc['cases'][name]
        rs=c['responses']
        test(c['outcome']=='PASS' and not c['first_gap'] and len(rs)==16,'FULL_NAMED_REPLIES')
        stream=streams[name]
        test([p[0] for p in stream]==list(range(2,2+len(stream))) and
             all(a[1]<b[1] for a,b in zip(stream,stream[1:])) and
             all(0<=p[2]<256 for p in stream),'NATIVE_ORDER')
        def part(start,end):
            return stream[start-2:end-1]
        identity=part(5,18)
        test(bytes(p[2] for p in identity)==ID and c['id']['id_ascii']=='5040021620' and
             c['id']['raw_ecu_frame_hex']==ID.hex() and c['id']['accepted_by_live_parser'] and
             [p[1] for p in identity]==c['id']['ecu_byte_ticks'] and identity[-1][1]<rs[0]['request_tick'],
             'REAL_ID_BEFORE_FIRST_STATUS')
        lines=native[name].splitlines()
        entries=[tuple(map(int,l.split(',')[1:])) for l in lines if l.startswith('PLANT_APPLIED,')]
        windows=[tuple(map(int,l.split(',')[1:])) for l in lines if l.startswith('CPU_WINDOW,')]
        test(len(entries)==16 and len(windows)==17 and
             all(all(v==0 for v in w[-5:]) for w in windows),'NO_RESET_WATCHDOG_LOSS')
        end=[l for l in lines if l.startswith('MODEL_END,')]
        edge_expect=3827 if rotating else 0
        test(end==[f'MODEL_END,16,{edge_expect},ROM_UNCHANGED,MASK_UNCHANGED'] and
             c['native_end']==end[0] and c['native_crank_edge_count']==edge_expect,'NATIVE_EDGE_WITNESS')
        test(stream[-1][1]<c['native_close_tick'] and c['native_close_tick']==(52337336 if rotating else 52337452),
             'NATIVE_CLOSE')
        rpms[name]=[]
        for i,r in enumerate(rs):
            it=entries[i]
            moving=rotating and i>=8
            test(it[0]==i and it[1]==r['request_tick']-320000 and
                 it[1]<=it[2]==r['input_apply_tick']<r['request_tick'] and
                 it[3:7]==((950000,4211,0,0) if moving else (0,0,0,0)) and it[7:]==ANALOG,
                 'ONLY_CRANK_CHANGED')
            end_line=r['wire_csv_last_line']
            frame_rows=part(end_line-5,end_line)
            frame=bytes(p[2] for p in frame_rows)
            expected_job=ORDER[i%8]
            test(r['slot']==i and r['job']==expected_job and r['request_tick']==20_000_000+2_000_000*i and
                 r['response_tick']==frame_rows[-1][1] and frame_rows[0][1]>r['request_tick'] and
                 len(frame)==6 and frame[0]==5 and frame[1]==2*i+3 and
                 frame[2]==(0xfe if i%8 in (0,6) else 0xfb) and
                 frame[3:5].hex()==r['payload_hex'] and frame[-1]==3 and frame.hex()==r['raw_response_hex'],
                 'RAW_STATUS_RESPONSE_JOIN')
            raw=frame[3] if i%8 in (0,6) else int.from_bytes(frame[3:5],'big')
            test(raw==r['raw'] and (i%8 not in FX or raw==FX[i%8]),'RAW_STATUS_VALUE')
            if i%8==0:
                rpms[name].append((i,raw,r['payload_hex'],r['response_tick']))
        before[name]=(entries[:8],rs[:8],part(2,rs[7]['wire_csv_last_line']))
    test(before[NAMES[0]]==before[NAMES[1]],'EXACT_PRE_ROTATION_PREFIX')
    test(rpms[NAMES[0]]==[(0,0,'0000',21140172),(8,0,'0000',37139724)] and
         rpms[NAMES[1]]==[(0,0,'0000',21140172),(8,23,'1700',37140114)],'TWO_RAW_RPM_RESULTS')
    return rpms

def check(root):
    doc=json.loads((root/'evidence.json').read_text())
    test(doc['reproducer_sha256']==sha((root/'reproduce.py').read_bytes()),'EXACT_REPRODUCER')
    native={}
    streams={}
    for name in NAMES:
        f=root/'captures'/name
        b=(f/'native.log').read_bytes()
        test(sha(b)==doc['cases'][name]['full_local_capture_sha256']['native.log'],'NATIVE_LOG_HASH')
        native[name]=b.decode('ascii')
        with (f/'ecu_rx.csv').open(newline='',encoding='ascii') as fh:
            streams[name]=[tuple(int(r[k]) for k in ('original_wire_csv_line','model_tick','ecu_byte'))
                           for r in csv.DictReader(fh)]
    result=validate(doc,native,streams)
    corruptions = []
    p=copy.deepcopy(doc);p['input_file_sha256']['mask.bin']='0'*64
    corruptions.append(('wrong_mask',p,native,streams))
    p=copy.deepcopy(doc);p['cases'][NAMES[0]]['id']['id_ascii']='0000000000'
    corruptions.append(('invented_id',p,native,streams))
    p=copy.deepcopy(doc);p['cases'][NAMES[1]]['responses'][8]['payload_hex']='0000'
    p['cases'][NAMES[1]]['responses'][8]['raw']=0
    corruptions.append(('stale_zero_at_rotating_slot',p,native,streams))
    p=copy.deepcopy(doc);p['cases'][NAMES[0]]['responses'].pop(8)
    corruptions.append(('zero_input_without_complete_status',p,native,streams))
    n=dict(native);n[NAMES[1]]=n[NAMES[0]]
    corruptions.append(('swapped_native_rotation_log',doc,n,streams))
    negative={}
    for label,p,n,s in corruptions:
        try:
            validate(p,n,s)
        except ValueError as err:
            negative[label]=str(err)
        else:
            raise ValueError('FALSE_ACCEPT '+label)
    return {'status':'PASS','runtime_started_by_this_check':False,'raw_response_joins':32,'identity_joins':2,
            'exact_equal_initial_replies':8,'rpm_rows':result,'negative_controls_rejected':negative}
if __name__=='__main__':
    root=Path(sys.argv[1] if len(sys.argv)>1 else Path(__file__).parent)
    print(json.dumps(check(root),indent=2,sort_keys=True))
