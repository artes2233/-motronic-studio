"""Verify the saved named speed test. No subprocess, VM, or network."""
from __future__ import annotations
import argparse, csv, hashlib, io, json
from pathlib import Path
from collections import Counter

NAMES=('p22_A1','p22_A2','p22_idle_control')
SPEED='STATUS_GESCHWINDIGKEIT'
RPM='STATUS_MOTORDREHZAHL'
H=lambda b:hashlib.sha256(b).hexdigest()
def need(value,message):
    if not value:raise ValueError(message)
def read_run(path):
    return json.loads((path/'run.json').read_bytes())
def records(path):
    mapped={'P22_EVENT':[],'SPEED_COUNTER_RETIRE':[],'SPEED_PUBLISH_RETIRE':[],'SPEED_REPLY_OPERAND':[]}
    for no,line in enumerate((path/'native.log').read_text().splitlines(),1):
        group,*v=line.split(',')
        if group not in mapped:continue
        if group=='SPEED_REPLY_OPERAND':v=(int(v[0]),int(v[1],16),int(v[2],16),int(v[3]))
        else:v=tuple(map(int,v))
        mapped[group].append((no,*v))
    return mapped
def parse_tape(path):
    l=(path/'fixed_boot_input.csv').read_text().splitlines()
    p=[tuple(int(x) for x in (t,i,v)) for t,k,i,v in (x.split(';') for x in l) if k=='P22_MODEL']
    return [x for x in l if ';P22_MODEL;' not in x],p
def verify_saved(root):
    def wire(p):
        with (p/'native_wire.csv').open() as f:
            return [tuple(map(int,v.values())) for v in csv.DictReader(f)]
    out={}; schedule={}; rates={}; sts={}; proofs={}
    for lane in NAMES:
        p=root/lane; run=read_run(p)
        rawwire=wire(p); boot,levels=parse_tape(p)
        need(run['status']=='PASS' and not run['failure'] and len(run['dme31_status_observations'])==117,
             (lane,'117_NATIVE_STATUS',run.get('failure')))
        need(run['native_close_tick']>rawwire[-1][0] and run['native_end'].endswith(',ROM_UNCHANGED,MASK_UNCHANGED'),(lane,'NATIVE_CLOSE_ROM_MASK'))
        need(rawwire[0][0]<rawwire[-1][0] and bytes(q[1] for q in rawwire[6:16])==b'5040021620',(lane,'F6'))
        need(all(r[1]==(q[2]^255) for q,r in zip(rawwire[-4:],rawwire[-3:])),(lane,'CLOSE_ACK'))
        need(run['wire_sha256']==H((p/'native_wire.csv').read_bytes()) and run['virtual_input_tape_sha256']==H((p/'fixed_boot_input.csv').read_bytes()),(lane,'PROVENANCE'))
        count=Counter(r['job'] for r in run['dme31_status_observations'])
        need(len(count)==9 and set(count.values())=={13},(lane,'EACH_OF_NINE_JOBS'))
        speed=[r for r in run['dme31_status_observations'] if r['job']==SPEED]
        rpm=[r for r in run['dme31_status_observations'] if r['job']==RPM]
        rates[lane]=[r['raw'] for r in rpm]
        schedule[lane]=(boot,run['model_input_producer'])
        a=records(p)
        applied=a['P22_EVENT'];irq=a['SPEED_COUNTER_RETIRE'];pub=a['SPEED_PUBLISH_RETIRE'];op=a['SPEED_REPLY_OPERAND']
        need([x[1:] for x in levels]==[(0,x[3]) for x in applied] and [x[0] for x in levels]==[q[1] for q in applied],(lane,'SIGNED_INPUTS_REACH_P22_MODEL'))
        n=73 if lane!='p22_idle_control' else 0
        rises=[q for q in applied if q[4]]
        need(len(rises)==len(irq)==n and all(x[5:7]==(1,1) for x in rises),(lane,'RISING_EDGE_NATIVE_IRQ',len(rises),len(irq)))
        need(all(q[2]-q[1]<64 and q[2]>=q[1] for q in applied),(lane,'MODELED_APPLICATION_TIME'))
        for k,(e,x) in enumerate(zip(rises,irq)):
            next_tick=rises[k+1][2] if k+1<n else run['native_close_tick']
            need(e[2]<=x[1]<x[2]<next_tick and x[4]==x[3]+1,(lane,'EXACT_ONCE_NATIVE_INCREMENT',e,x))
        need(sum(q[-1] for q in pub)==n,(lane,'PUBLISHED_COUNTS_RECONCILE'))
        need(len(op)==26,(lane,'ONLY_13_TWO_BYTE_NATIVE_READS',len(op)))
        held=[]
        for r in speed:
            head=r['wire_csv_first_line']-2
            end=r['wire_csv_last_line']-2
            assert rawwire[head][0]+rawwire[head][3]==r['request_tick']
            frame=bytes(x[1] for x in rawwire[end-5:end+1])
            need(frame[0]==5 and frame[1]==r['sequence'] and frame[2]==0xfe and frame[-1]==3 and
                 frame.hex()==r['raw_response_hex'] and frame[3:-1].hex()==r['payload_hex'] and rawwire[end][0]==r['response_tick'],(lane,'EXACT_FRAME'))
            obs=[q for q in op if r['request_tick']<q[1]<rawwire[end-5][0]]
            need([q[2:] for q in obs]==[(0x2cb4,0x4642,frame[3]),(0x2cb4,0x4643,frame[4])],(lane,'EXACT_TWO_NATIVE_OPERANDS',r['slot'],obs,frame.hex()))
            need(r['raw']==frame[3] and r['raw_encoding']==r['diagnostic_unit']=='RAW8' and r['applied_input_name'] is None,
                 (lane,'SPEED_IS_FIRST_RAW_BYTE_ONLY'))
            preceding=[q for q in pub if q[2]<=obs[0][1]]
            need(preceding and preceding[-1][-1]==frame[3],(lane,'LATEST_NATIVE_PUBLICATION_MATCHES_READ'))
            held.append({'slot_zero_based':r['slot'],'native_sequence':r['sequence'],'native_final_byte_tick':r['response_tick'],
                         'raw_speed_counter':frame[3],'adjacent_adc6_byte_not_speed':frame[4],'native_read_line':obs[0][0],
                         'native_read_tick':obs[0][1],'latest_publication_line':preceding[-1][0],
                         'latest_publication_tick':preceding[-1][2],'raw_wire_response_lines':[end-3,end+2]})
        seq=[x['raw_speed_counter'] for x in held]
        sts[lane]=seq; proofs[lane]=held
        need((seq[0]==seq[-1]==0 and max(seq)>0) if n else set(seq)=={0},(lane,'RAW_CHANGE_AND_RETURN',seq))
        out[lane]={'run_sha256':H((p/'run.json').read_bytes()),'input_tape_sha256':run['virtual_input_tape_sha256'],
                   'wire_sha256':run['wire_sha256'],'native_log_sha256':H((p/'native.log').read_bytes()),
                   'native_close_tick':run['native_close_tick'],'full_native_replies':117,'speed_replies':13,
                   'raw8_speed_by_slot':seq,'native_rises':n,'native_isr_increments':len(irq),'sum_native_publications':sum(q[-1] for q in pub)}
    need(schedule[NAMES[0]]==schedule[NAMES[1]]==schedule[NAMES[2]],'ONLY_DEDICATED_VIRTUAL_P22_SIGNAL_DIFFERS')
    need(rates[NAMES[0]]==rates[NAMES[1]]==rates[NAMES[2]],('DISTINCT_FROM_RPM_WITH_MATCHED_CRANK',rates))
    for f in ('run.json','diagnostic.csv','native_wire.csv','native.log','fixed_boot_input.csv','plant_inputs.csv'):
        need((root/NAMES[0]/f).read_bytes()==(root/NAMES[1]/f).read_bytes(),('A1_A2_BYTES',f))
    i=max(range(13),key=lambda j:sts[NAMES[0]][j])
    return {'status':'PASS_FRESH_NINTH_STOCK_DME31_NAMED_JOB_VIRTUAL_ONLY','roles':out,
            'scope':'NAMED_READ_ONLY; unchanged B25 firmware and mask; virtual P22 hypothesis, no physical speed or hardware interface',
            'P22_heldout':{'treatment':proofs[NAMES[0]][i],'no_p22_control':proofs[NAMES[2]][i]},
            'identical_model_clock_schedule_and_analog_inputs':True,
            'same_diagnostic_rpm_raw_sequence':rates[NAMES[0]],'repeated_captures_exact':True}
if __name__=='__main__':
    a=argparse.ArgumentParser(description=__doc__);a.add_argument('capture',type=Path)
    print(json.dumps(verify_saved(a.parse_args().capture),sort_keys=True,indent=2))
