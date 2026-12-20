#!/usr/bin/env python3
"""Verify saved 30-second virtual DME31 captures. Does not launch a VM or send bytes."""
from collections import Counter
from pathlib import Path
import argparse,csv,hashlib,json
HERE=Path(__file__).resolve().parent
PROFILE={'stock':'57302f5be00760fae50a1a4e033a19ba7206b0709201f44d5e21f086f4536822',
         'mask':'5923ed1baf97bf52dcd9b01f62e9414239412af846ad310ae63c539a473e61b8',
         'prg':'e92eeb2b994374e2b6621f5ae73211724488f38ccac21206eea9a2353e5ee47b'}
JOB=[
('STATUS_MOTORDREHZAHL',1,0x00cd,None),
('STATUS_MOTORTEMPERATUR',8,8,('MUX',1,852)),
('STATUS_AN_LUFTTEMPERATUR',8,7,('MUX',0,840)),
('STATUS_LMM_VOLT',8,0,('ADC',0,400)),
('STATUS_DKP_VOLT',8,2,('ADC',2,333)),
('STATUS_UBATT',8,3,('ADC',3,444)),
('STATUS_ZUENDWINKEL',1,0x00ae,None),
('STATUS_L_SONDE',8,6,('ADC',6,777))]
ROLES=('step_A1','step_A2','constant_IAT_ECT_ADC6','drop_ADC6_return_terminator')
KEY_NATIVE_WAKESHA='7bc60fe595cc5292fcf38c7e18383e075eb21c8f38b81c26485cdd68c746dd11'
COLUMNS=('source','scenario','run_id','capture_sha256','wire_sha256','tape_sha256','rom_sha256','mask_sha256','prg_sha256',
         'job','epoch','seq','request_tick_model','last_reply_tick_model','first_wire_line','last_wire_line',
         'request_hex','response_hex','raw','display','display_unit','virtual_input_raw','original_display_scope')
SHA=lambda b:hashlib.sha256(b).hexdigest()
def need(x,e):
    if not x:raise ValueError(e)
def j(p):return json.loads(p.read_bytes())
def save(o):return (json.dumps(o,sort_keys=True,indent=2,ensure_ascii=True)+'\n').encode('ascii')

def check_capture(d,role,raw,ref):
    rec=j(d/'run.json');w=rec['wire'];rows=rec['rows']
    need(ref['native_capture_sha256']==SHA((d/'run.json').read_bytes()),'CAPTURE_SHA')
    need(ref['wire_sha256']==SHA((d/'wire30.csv').read_bytes()),'WIRE_SHA')
    need(ref['input_tape_sha256']==rec['tape_sha256']==SHA((d/'input_tape.csv').read_bytes()),'INPUT_SHA')
    need(ref['diagnostic_csv_sha256']==SHA((d/'diagnostic30.csv').read_bytes()),'SOURCE_CSV_SHA')
    need(ref['native_observation_sha256']==SHA((d/'native_stderr.txt').read_bytes()),'NATIVE_OBSERVATION_SHA')
    expected_id=SHA(('\0'.join([raw['batch'],role,ref['native_capture_sha256'],ref['wire_sha256'],ref['input_tape_sha256'],
                               PROFILE['stock'],PROFILE['mask'],PROFILE['prg']])).encode())
    need(ref['session_sha256']==expected_id,'UNIQUE_BOUND_SESSION')
    need(ref['status']==rec['status'] and ref['responses']==len(rows) and ref['wire_rows']==len(w) and
         ref['close_tick']==rec['close_tick'],'BOUND_RECEIPT_OUTCOME')
    with (d/'wire30.csv').open() as f: source_rows=list(csv.reader(f))
    need([[int(n) for n in r] for r in source_rows[1:]]==w,'EXACT_CAPTURED_WIRE')
    need([e[1] for e in w[:3]]==[0x55,0,0x81] and bytes(e[1] for e in w[6:16])==b'5040021620' and
         rec['identity_debug']=='35303430303231363230','ACTUAL_STOCK_ID')
    need(w[0][0]==17558674 and w[16][0]==19082456,'ACTUAL_WAKE_AND_IDENT_END')
    with (d/'diagnostic30.csv').open() as f: dg=list(csv.DictReader(f))
    need(len(dg)==len(rows) and all(x['job']==y['job'] and int(x['seq'])==y['seq'] and int(x['raw'])==y['raw'] and
         int(x['response_tick'])==y['response_tick'] for x,y in zip(dg,rows)),'RAW_DIAGNOSTIC_FILE_BINDING')
    tape=[(int(t),k,int(i),int(v)) for t,k,i,v in (x.split(';') for x in (d/'input_tape.csv').read_text().splitlines())]
    l=[r for r in tape if r[1]=='BUS']
    need(len(l)==11 and l[0]==(0,'BUS',24640,1) and l[1][0]==68182 and l[-1][-1]==1 and all(v in (0,1) for _,_,_,v in l),'PRESCHEDULED_MODEL_WAKE_AND_IDLE')
    native=(d/'native_stderr.txt').read_text()
    polls=[x for x in native.splitlines() if x.startswith('POLL_PASSIVE,')]
    need(polls and 'POLL_BASELINE,' not in native and any(x.endswith(',1') for x in polls[200:]),'PASSIVE_CLOCK_OBSERVATION')
    incomplete=role==ROLES[-1]
    markers=[i for i,e in enumerate(w) if e[3]>3200]
    need(len(markers)==len(rows)+1,'EXACT_REQUEST_CAPTURES')
    if incomplete:
        f=rec['failure']
        need(rec['status']=='PASS_FAIL_CLOSED' and len(rows)==87 and len(w)==941 and rec['close_tick'] is None,'NO_FALSE_CLOSED_SESSION')
        need(f['code']=='TESTER_DROPPED_NATIVE_TERMINATOR' and f['observation_after_loss']=='UNKNOWN' and f['native_had_byte'] and
             f['deadline']==195517396 and f['tick']==195005642 and f['client_status']=='inter-byte timeout' and
             w[-1]==[195005642,3,-1,0], 'DROPPED_TERMINATOR_AND_TIMEOUT')
    else:
        need(rec['status']=='PASS' and len(rows)==120 and len(w)==1280 and rec['close_tick']>w[-1][0]>=260000000,
             'REAL_PEER_CLOSE_AFTER_FULL_SESSION')
        need(Counter(r['job'] for r in rows)=={i[0]:15 for i in JOB},'EIGHT_JOBS_EXACTLY_15_EACH')
    records=[];matches=0
    for i,z in enumerate(rows):
        lo,hi=markers[i:i+2]; expected_job,cmd,which,direct=JOB[i%8]
        expected_t=20_000_000+i*2_000_000
        q=bytes(s[2] for s in w[lo:hi-5]); a=bytes(s[1] for s in w[hi-5:hi+1])
        need(z['job']==expected_job and z['epoch']==1 and z['seq']==q[1]+1==a[1] and a[1]==2*i+3,'EXACT_JOB_AND_SEQUENCE')
        need(len(a)==6 and a[0]==5 and a[-1]==q[-1]==3 and q[0]+1==len(q) and q[2]==cmd,'STRICT_WIRE_FRAME')
        if cmd==8:
            need(a[2]==0xfb and len(q)==5 and q[3]==which,'NAMED_ADC_WIRE')
        else:
            need(a[2]==0xfe and len(q)==7 and int.from_bytes(q[4:6],'big')==which,'NAMED_RAW_STATUS_WIRE')
        need(bytes.fromhex(z['payload_hex'])==a[3:5] and
             all(w[lo+1+k][1]==(b^255) for k,b in enumerate(q[:-1])) and
             all(w[hi-5+k][2]==(b^255) for k,b in enumerate(a[:-1])),'RAW_WIRE_AND_ACKS')
        t0=w[lo][0]+w[lo][3];t1=w[hi][0]
        need(t0==expected_t and t0<t1<t0+2_000_000 and z['response_tick']==t1,'ESTABLISHED_REQUEST_AND_REPLY_TICK')
        if not incomplete:
            need(z['request_tick']==t0 and z['response_tick']==t1 and z['joint_wire']=={'from_row':lo+2,'to_row':hi+2} and
                 bytes.fromhex(z['request_hex'])==q and bytes.fromhex(z['response_hex'])==a,'ROW_TO_OWN_WIRE_BINDING')
        virtual_in=None
        if direct:
            k,ch,base=direct
            recent=[(t,v) for t,kind,c,v in tape if kind==k and c==ch and t<=t1]
            before=[v for t,v in recent if t<=t0];virtual_in=before[-1] if before else base
            need(not any(t0<t<=t1 for t,v in recent) and z['raw']==virtual_in==int.from_bytes(a[3:5],'big') and 0<=virtual_in<=1023,
                 'RAW10_FROM_THIS_SIMULATED_INPUT')
            matches+=1
        else:need(z['raw']==a[3],'RAW_DERIVED_STATUS')
        records.append(['RECORDED_VIRTUAL_STOCK_DME31',role,expected_id,ref['native_capture_sha256'],ref['wire_sha256'],ref['input_tape_sha256'],
                        PROFILE['stock'],PROFILE['mask'],PROFILE['prg'],expected_job,z['epoch'],z['seq'],t0,t1,
                        lo+2,hi+2,q.hex(' '),a.hex(' '),z['raw'],z['display'],z['display_unit'],virtual_in,'DIOLUM_SOFTWARE_DISPLAY_ONLY'])
    if incomplete:
        bad_start=markers[-1]
        b=w[bad_start:]; s=bytes(p[1] for p in b[-6:])
        need(w[bad_start][0]+w[bad_start][3]==194_000_000 and s[1]==177 and s[3:5]==b'\3\11' and s[-1]==3 and rows[-1]['seq']==175,'RETURNED_777_WAS_NOT_A_PUBLISHED_VALUE')
        old=[z for z in rows if z['job']=='STATUS_L_SONDE'][-1]
        need(old['seq']==161 and old['raw']==800 and all(z['seq']!=177 for z in rows),'HISTORICAL_800_IS_NOT_CURRENT')
    return rec,records,matches
def main():
    ap=argparse.ArgumentParser(description=__doc__);ap.add_argument('--emit',action='store_true');a=ap.parse_args()
    root=HERE/'captures'; receipt=j(root/'receipt.json')
    need(receipt['status']=='PASS_EIGHT_JOB_30S_WITH_FIXED_DIGITAL_WAKE' and receipt['tested_jobs']==8 and
         receipt['normal_prg_catalog_total']==34 and receipt['physical_sessions']==0 and
         receipt['wake_predecessor_sha256']==KEY_NATIVE_WAKESHA and receipt['normal_prg_sha256']==PROFILE['prg'] and
         receipt['base_model_pins']['7951.bin']==PROFILE['stock'] and receipt['base_model_pins']['mask.bin']==PROFILE['mask'],
         'VERIFIED_SCOPE')
    need(receipt['runner_sha256']==SHA((HERE/'runtime/run_dme31_eight_pc_free.py').read_bytes()),'RUNTIME_IMPLEMENTATION_IDENTITY')
    statuses={}; all_r={}; direct=0
    for role in ROLES:
        frm=root/role; r,data,n=check_capture(frm,role,receipt,receipt['runs'][role]);all_r[role]=r;direct+=n
        statuses[role]=len(data); f=frm/'diagnostic_verified.csv'
        if a.emit:
            with f.open('w',newline='') as f2:
                writer=csv.writer(f2);writer.writerow(COLUMNS);writer.writerows(data)
        with f.open() as f2:
            need(list(csv.reader(f2))==[list(COLUMNS)]+[['' if n is None else str(n) for n in x]for x in data],'SOURCE_BOUND_EXPORTED_ROWS')
    need(all_r['step_A1']==all_r['step_A2'] and len({t['session_sha256'] for t in receipt['runs'].values()})==4,
         'IDENTICAL_MEASURED_REPEAT_DISTINCT_SESSION_IDENTITIES')
    normal=all_r['step_A1'];control=all_r['constant_IAT_ECT_ADC6'];fault=all_r['drop_ADC6_return_terminator']
    need(len(fault['rows'])==87 and [(r['job'],r['seq'],r['raw'],r['response_tick']) for r in fault['rows']]==
         [(r['job'],r['seq'],r['raw'],r['response_tick']) for r in normal['rows'][:87]],'LOSS_ACCEPTED_PREFIX_ONLY')
    need(fault['wire'][:-1]==normal['wire'][:len(fault['wire'])-1] and fault['wire'][-1][:2]==normal['wire'][len(fault['wire'])-1][:2],
         'ONLY_DROPPED_DELIVERY_AFTER_NATIVE_BYTE')
    cp=lambda role:Counter((root/role/'input_tape.csv').read_text().splitlines())
    t1=cp('step_A1');t2=cp('constant_IAT_ECT_ADC6');diff=t1-t2
    need(sum(diff.values())==7 and not(t2-t1) and cp('drop_ADC6_return_terminator')==t1 and
         all(';MUX;0;' in x or ';MUX;1;' in x or ';ADC;6;' in x for x in diff),
         'SAME_DIGITAL_WAKE_SEPARATE_ONE_CHANNEL_STEPS')
    for job,expected in [('STATUS_AN_LUFTTEMPERATUR',[840,620,840]),('STATUS_MOTORTEMPERATUR',[852,710,852]),('STATUS_L_SONDE',[777,650,800,777])]:
        seq=[]
        for r in normal['rows']:
            if r['job']==job and (not seq or seq[-1]!=r['raw']):seq.append(r['raw'])
        need(seq==expected and {r['raw'] for r in control['rows'] if r['job']==job}=={expected[0]},'TREATMENT_VS_CONSTANT_CONTROL')
    need(direct==335,'TOTAL_EXACT_MODEL_INPUT_MATCHES')
    res={'status':'PASS_SAVED_INDEPENDENT_WAKE_AND_EIGHT_STOCK_JOBS','finite_sessions':4,'complete_30_model_second_sessions':3,
         'complete_accepted_includes_87_prefix':sum(statuses.values()),'raw_ADC_matches':direct,'negative_current_value':'UNKNOWN',
         'archived_scope':'VIRTUAL_READ_ONLY','new_VM_runs_from_check':0,'physical_sessions':0}
    print(json.dumps(res,ensure_ascii=False))
if __name__=='__main__':main()
