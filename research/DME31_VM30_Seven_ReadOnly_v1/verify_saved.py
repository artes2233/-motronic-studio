#!/usr/bin/env python3
"""Verify the archived Motronic VM30 release; this script never launches a VM."""
from collections import Counter
import argparse,csv,hashlib,json,sys
from pathlib import Path
NORMAL='e92eeb2b994374e2b6621f5ae73211724488f38ccac21206eea9a2353e5ee47b'
ROM='57302f5be00760fae50a1a4e033a19ba7206b0709201f44d5e21f086f4536822'
MASK='5923ed1baf97bf52dcd9b01f62e9414239412af846ad310ae63c539a473e61b8'
HIST_CATALOG='0fcc1c877112b3ebbb6d9fd00a7d42c42a977a0f5f2104660041b9055bef459a'
KEYS=['STATUS_MOTORDREHZAHL','STATUS_MOTORTEMPERATUR','STATUS_LMM_VOLT','STATUS_DKP_VOLT','STATUS_UBATT','STATUS_ZUENDWINKEL','STATUS_L_SONDE']
ADC=dict(zip((KEYS[i] for i in (1,2,3,4,6)),(('MUX',1,852),('ADC',0,400),('ADC',2,333),('ADC',3,444),('ADC',6,777))))
FIELDS=['source','scenario','run_id','run_sha256','prg_sha256','rom_sha256','mask_sha256','wire_sha256','input_tape_sha256',
        'epoch','seq','job','request_tick','response_tick','request_s','response_s','wire_first_row','wire_last_row',
        'request_hex','response_hex','raw','display','display_unit','input','expected_raw']
def need(v,s):
    if not v:raise ValueError(s)
def sha(b):return hashlib.sha256(b).hexdigest()
def rd(p):
    return json.loads(p.read_bytes())
def th(x, n=64):
    return len(x)==n and all(c in '0123456789abcdef' for c in x)
def verify_single(row,wire,tape):
    lo=row['joint_wire']['from_row']-2
    hi=row['joint_wire']['to_row']-2
    need(0<=lo<hi<len(wire),'ROW_REFS')
    r=bytes(w[2] for w in wire[lo:hi-5])
    a=bytes(w[1] for w in wire[hi-5:hi+1])
    need(a==bytes.fromhex(row['response_hex']) and r==bytes.fromhex(row['request_hex']) and a[-1]==r[-1]==3,'NATIVE_WIRE_SHAPE')
    need(r[1]+1==row['seq']==a[1] and r[0]+1==len(r) and a[0]+1==len(a),'BOUND_SEQUENCE_AND_LENGTH')
    need(row['request_tick']==wire[lo][0]+wire[lo][3] and row['response_tick']==wire[hi][0] and row['epoch']==1,'BOUND_EXACT_TIME')
    need(all(wire[lo+1+i][1]==v^255 for i,v in enumerate(r[:-1])) and all(wire[hi-5+i][2]==v^255 for i,v in enumerate(a[:-1])),'BOUND_COMPLEMENTS')
    need(bytes.fromhex(row['payload_hex'])==a[3:5],'DATA_BYTES')
    if row['job'] in ADC:
        k,i,base=ADC[row['job']]
        ts=[(t,v) for t,s,u,v in tape if s==k and u==i]
        x=[v for t,v in ts if t<=row['request_tick']]
        value=x[-1] if x else base
        need(not any(row['request_tick']<t<=row['response_tick'] for t,_ in ts),'INPUT_DURING_RESPONSE')
        need(0<=row['raw']==int.from_bytes(a[3:5],'big')==row['expected_raw']==value<=1023,'RAW10_FROM_THIS_CAPTURE')
    else:
        need(row['expected_raw'] is None and row['raw']==a[3],'RAW_STATUS_NOT_ANALOG_CONVERSION')

def verify(base,emit=False):
    p=base/'captures'
    r=rd(p/'receipt.json')
    need(r['status']=='PASS_VM30_SEVEN_NAMED_STOCK_JOBS' and r['verification_count']==4,'RECEIPT_STATUS')
    need((r['pins']['7951.bin'],r['pins']['mask.bin'],r['normal_prg_sha256'])==(ROM,MASK,NORMAL),'PROFILE')
    need(r['gui']=='NOT_RUN' and r['physical_sessions']==0 and not r['ediabas_prg_executed'],'SCOPE_LABELS')
    need(th(r['session_batch'],32),'SESSION_BATCH')
    need(r['runner_sha256']==sha((base/'runtime/run_dme31_vm30_seven.py').read_bytes()),'RUNTIME_PIN')
    cat=(base/'protocol/normal_job_catalog.json').read_bytes()
    need(sha(cat)==HIST_CATALOG and len(json.loads(cat)['entries'])==34,'STATIC_CATALOG')
    captures={};ids=set();direct=0;raw_examples={}
    for role in ('step_A1','step_A2','constant_ADC6','dropped_rx_terminator'):
        folder=p/role;s=folder/'run.json';z=rd(s);caps=sha(s.read_bytes());ws=sha((folder/'wire30.csv').read_bytes())
        need(r['runs'][role]['result_sha256']==caps,'JSON_CAPTURE_SHA')
        tl=(folder/'input_tape.csv').read_bytes();tape=[]
        for line in tl.decode().splitlines():
            t,k,i,v=line.split(';');tape.append((int(t),k,int(i),int(v)))
        need(sha(tl)==z['tape_sha256'],'CAPTURE_INPUT_SHA')
        with (folder/'wire30.csv').open() as f:
            lines=list(csv.reader(f))
        need([[int(n) for n in l] for l in lines[1:]]==z['wire'],'RAW_WIRE_FILE_RENDERS_EXACT_NATIVE_BYTES')
        runtime_id=sha(('\0'.join([r['session_batch'],role,caps,z['tape_sha256'],ROM,MASK,NORMAL])).encode())
        need(runtime_id not in ids,'DISTINCT_RUN_IDENTITIES')
        ids.add(runtime_id)
        captures[role]=z
        with (folder/'diagnostic30.csv').open() as f:
            d=list(csv.DictReader(f))
        need(len(d)==len(z['rows']) and all(x['job']==y['job'] and int(x['seq'])==y['seq'] and int(x['response_tick'])==y['response_tick'] and int(x['raw'])==y['raw'] for x,y in zip(d,z['rows'])),'DIAGNOSTIC_FILE_NOT_STALE')
        if role=='dropped_rx_terminator':
            fe=z['failure']
            need(z['status']=='PASS_FAIL_CLOSED','FAULT_STATUS')
            need(len(z['rows'])==111 and z['close_tick'] is None and fe['attempt']=='lambda_adc6' and fe['code']=='TESTER_DROPPED_NATIVE_TERMINATOR','FAULT_BOUNDARY')
            need(fe['observation_after_loss']=='UNKNOWN' and fe['client_status']=='inter-byte timeout' and fe['deadline']>fe['tick']==z['wire'][-1][0]
                 and z['wire'][-1][1:]==[3,-1,0],'DROP_AND_TIMEOUT_WITH_NO_NEW_VALUE')
            continue
        need(z['status']=='PASS' and z['close_tick']==260362042 and len(z['wire'])==1290 and z['close_tick']>z['wire'][-1][0],'ACKNOWLEDGED_NATIVE_CLOSE')
        need(z['virtual_window']==[20_000_000,260_000_000] and z['model_nominal_ticks_per_second']==8_000_000 and len(d)==120,'30_MODEL_SECOND_WINDOW')
        need(Counter(k['job'] for k in z['rows'])==Counter({k:18 if i==0 else 17 for i,k in enumerate(KEYS)}),'EXPECTED_PER_JOB_COUNT')
        expected=[]
        for i,x in enumerate(z['rows']):
            need(x['job']==KEYS[i%7] and x['request_tick']==20_000_000+i*2_000_000,'EXACT_JOB_CLOCK')
            verify_single(x,z['wire'],tape)
            direct+=x['job'] in ADC
            if x['job']=='STATUS_L_SONDE':
                raw_examples.setdefault(role,[]).append(x['raw'])
            expected.append(['RECORDED_FRESH_VIRTUAL_STOCK',''+role,runtime_id,caps,NORMAL,ROM,MASK,ws,z['tape_sha256'],
                x['epoch'],x['seq'],x['job'],x['request_tick'],x['response_tick'],x['request_s'],x['response_s'],
                x['joint_wire']['from_row'],x['joint_wire']['to_row'],x['request_hex'],x['response_hex'],x['raw'],x['display'],x['display_unit'],x['input'],x['expected_raw']])
        out=folder/'diagnostic_verified.csv'
        if emit:
            with out.open('w',newline='') as f:
                w=csv.writer(f); w.writerow(FIELDS); w.writerows(expected)
        with out.open() as f:
            need(list(csv.reader(f))==[FIELDS]+[['' if u is None else str(u) for u in row] for row in expected],'STRICT_SOURCE_BOUND_EXPORT')
    need(captures['step_A1']==captures['step_A2'] and direct==255,'DETERMINISTIC_REPEAT_AND_RAW_CHANNEL_TOTAL')
    need(set(raw_examples['step_A1'])=={650,777,800} and raw_examples['step_A1'][0]==raw_examples['step_A1'][-1]==777,'COMPLETE_AND_RETURNED_ADC6_CASE')
    need(raw_examples['constant_ADC6']==[777]*17,'ADC6_CONTROL')
    c=Counter((p/'constant_ADC6/input_tape.csv').read_text().splitlines())
    a=Counter((p/'step_A1/input_tape.csv').read_text().splitlines())
    need(sum((a-c).values())==3 and not (c-a) and all(';ADC;6;' in k for k in (a-c)),'ONLY_ADDED_ADC6_TREATMENT_VALUES')
    return {'status':'PASS_SAVED_VM30_READONLY','trusted_complete_runs':3,'complete_rows':360,'direct_adc_matches':255,'expected_incomplete_runs':1,'virtual_only':True,'new_VM_runs_from_verify':0}

if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--emit',action='store_true')
    a=parser.parse_args()
    b=verify(Path(__file__).resolve().parent,a.emit)
    print(json.dumps(b,ensure_ascii=False))
