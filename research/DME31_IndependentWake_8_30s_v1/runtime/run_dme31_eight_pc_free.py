#!/usr/bin/env python3
"""Eight named read-only DME31 jobs after a predefined digital wake in the fixed stock VM30 model."""
from __future__ import annotations
import argparse,hashlib,json,os,pathlib,secrets,subprocess,sys,tempfile,time
from collections import Counter
from types import MappingProxyType

import run_dme31_vm30_seven as vm
import run_dme31_fixed_wake_idle as wake
from normal_profile import NormalDME31
ROOT=pathlib.Path(__file__).resolve().parent
IAT='STATUS_AN_LUFTTEMPERATUR'; ECT='STATUS_MOTORTEMPERATUR'; O2='STATUS_L_SONDE'
WAKE_TICK=68182  # Established in the previously published virtual wake test; not a measured cable timing.
WAKE_PREDECESSOR_SHA='7bc60fe595cc5292fcf38c7e18383e075eb21c8f38b81c26485cdd68c746dd11'
TARGETS=(
    ('step_A1','treatment'),('step_A2','treatment'),
    ('constant_IAT_ECT_ADC6','control'),('drop_ADC6_return_terminator','fault'))
PLAN=((11,'MUX0',620),(27,'MUX0',840),(31,'MUX1',710),(47,'MUX1',852),
      (52,'ADC6',650),(67,'ADC6',800),(84,'ADC6',777))
EXPECTED={
    'STATUS_AN_LUFTTEMPERATUR':(840,620,840),
    'STATUS_MOTORTEMPERATUR':(852,710,852),
    'STATUS_L_SONDE':(777,650,800,777)}
SHA=lambda b:hashlib.sha256(b).hexdigest()
J=lambda o:(json.dumps(o,ensure_ascii=True,sort_keys=True,separators=(',',':'))+'\n').encode('ascii')
def need(x,msg):
    if not x:raise ValueError(msg)

KEYS={
    'speed_display':vm.KEYS['speed_display'],'ect_selector8':vm.KEYS['ect_selector8'],
    'iat_selector7':(IAT,'raw','display','MUX0'),
    'hlm_adc0':vm.KEYS['hlm_adc0'],'tps_adc2':vm.KEYS['tps_adc2'],'ubatt_adc3':vm.KEYS['ubatt_adc3'],
    'ignition_ae':vm.KEYS['ignition_ae'],'lambda_adc6':vm.KEYS['lambda_adc6']}
MODE_DISPLAY=vm.LocalStatus
class StrictEight(MODE_DISPLAY):
    queries=MappingProxyType({k:(NormalDME31.queries[k] if k=='iat_selector7' else MODE_DISPLAY.queries[k]) for k in KEYS})

def make_tape(out,is_control):
    prior=vm.drive.phases
    try:
        vm.drive.phases=[(s,3000,b,c,d,e) for s,_,b,c,d,e in prior]
        vm.drive.generate(out)
    finally:vm.drive.phases=prior
    retained=[]
    for t,k,i,v in (line.split(';') for line in out.read_text().splitlines()):
        t=int(t);i=int(i);v=int(v)
        if t>=vm.WIN and k in ('ADC','MUX'):continue
        need(k in ('BOARD','P23','HSI','ADC','MUX'),'STAGED_PASSIVE_INPUT_KIND')
        retained.append((t,k,i,v))
    retained.extend(((vm.WIN,'MUX',0,840),(vm.WIN,'MUX',1,852)))
    edges=wake.make_edges(WAKE_TICK,'documented_word')
    need(len(edges)==11 and edges[0]==(0,1) and edges[-1][1]==1,'FIXED_DIGITAL_IDLE_HELD_AFTER_FRAME')
    retained.extend((t,'BUS',24640,level) for t,level in edges)
    plan=[]
    if not is_control:
        for slot,name,v in PLAN:
            t=vm.WIN+slot*vm.STEP+1_600_000;k=name[:3];i=int(name[3:])
            retained.append((t,k,i,v));plan.append({'tick':t,'input':name,'raw':v})
    out.write_text(''.join(f'{t};{k};{i};{v}\n' for t,k,i,v in sorted(retained,key=lambda e:e[0])))
    return plan

def build_once(temp):
    old=(ROOT/'ecu.cpp').read_bytes()
    need(SHA(old)==vm.VM_PIN['ecu.cpp'],'PIN_BASE_MODEL')
    hook=b'''  auto old=c.input_bus[0x40];
  if(pc==0x2fae){
   if(c.mem[0x4518]==255&&c.mem[0x4519]==255&&!c.mem[0x46b5])started=true;
   if(started){unsigned bit=samples++/20;c.input_bus[0x40]=1+(bit==0?0:bit>=9?1:(0x10>>(bit-1))&1);}
  }
  step(c);
  if(pc==0x2fae)c.input_bus[0x40]=old;'''
    need(old.count(hook)==1,'EXACT_OLD_WAKE_HOST_WRAPPER')
    trace=b'''  if(pc==0x2fae&&samples<360){
   std::cerr<<"POLL_PASSIVE,"<<c.cycles<<","<<samples++<<","<<int(c.input_bus[0x40])-1<<"\\n";
  }
  step(c);'''
    new=old.replace(hook,trace)
    need(b'0x4518' not in new and new.count(b'c.input_bus[0x40]')==1 and b'c.cycles<265000000' in new,'WAKE_NEVER_SET_BY_LIVE_PC_OR_RAM')
    src=temp/'stock_model_host_no_pc_wake.cpp';src.write_bytes(new)
    exe=temp/'stock_model_host'
    subprocess.run(['g++','-O2','-std=c++17','-fwrapv','-I'+str(ROOT),str(src),'-o',str(exe)],cwd=ROOT,env=vm.ENV,
                   capture_output=True,timeout=35,check=True)
    return exe,{'base_host_source_sha256':SHA(old),'built_host_source_sha256':SHA(new),'worker_sha256':SHA(exe.read_bytes()),
                 'host_model_diff':'remove wake feedback and retain passive observation; same stock CPU core and long horizon' }

def stage():
    lambda_job=vm.pins()
    src=pathlib.Path(wake.__file__).read_bytes()
    need(SHA(src)==json.loads((ROOT/'wake_source_pin.json').read_bytes())['published_runtime_sha256'],'PUBLISHED_NO_PC_WAKE_SOURCE')
    import normal_profile
    row=normal_profile.META['matrix']['Ansauglufttemp']
    need(row['QUELLE']=='ADC' and row['ZELLE']=='0x07' and row['ORD']=='HL','NORMAL_NAMED_IAT_RAW10')
    need(len(StrictEight.queries)==8 and StrictEight.queries['lambda_adc6'].addr==lambda_job['selector'],'STRICT_EIGHT_PROFILE')
    vm.KEYS=KEYS
    vm.BASE={**vm.BASE,'MUX0':840}
    vm.LocalStatus=StrictEight
    vm.make_tape=make_tape
    vm.DEAD_SLOT=87 # first returned ADC6 (777); previous fully observed L_SONDE value=800

def signature(case):
    rows=case['rows']; idx=Counter(r['job'] for r in rows)
    active={j:[] for j in EXPECTED}
    for x in rows:
        j=x['job']
        if j in active and (not active[j] or active[j][-1]!=x['raw']):active[j].append(x['raw'])
    return {'status':case['status'],'responses':len(rows),'wire_rows':len(case['wire']),
            'id_payload':case['identity_debug'],'close_tick':case['close_tick'],'counts':dict(idx),'value_order':active,
            'failure':case['failure']}

def check_complete(x,mode):
    s=signature(x)
    need(s['status']=='PASS' and s['responses']==120 and set(s['counts'])=={k[0] for k in KEYS.values()} and set(s['counts'].values())=={15},'FULL_RUNTIME_EIGHT_CADENCE')
    need(s['id_payload']=='35303430303231363230' and s['close_tick'] and s['close_tick']>x['wire'][-1][0]>=vm.END,'STOCK_ID_AND_NATIVE_CLOSE')
    for j,r in EXPECTED.items():
        need(s['value_order'][j]==([r[0]] if mode=='control' else list(r)),'RAW_INPUT_OUTCOME '+j)
    need(sum(r['expected_raw'] is not None and r['expected_raw']==r['raw'] for r in x['rows'])==90,'DIRECT_RAW_CORRESPONDENCE')
    if mode=='control':need(not x['events'],'UNALTERED_SEPARATE_SENSOR_CONTROL')
    else:need(len(x['events'])==7 and all(b['tick']>a['tick'] for a,b in zip(x['events'],x['events'][1:])),'NONOVERLAPPING_SINGLE_INPUT_PHASES')
    return s
def check_fault(x,copy_ok):
    s=signature(x);f=s['failure']
    need(s['status']=='PASS_FAIL_CLOSED' and len(x['rows'])==87 and s['close_tick'] is None,'NOT_A_CLOSED_SUCCESS_AFTER_FRAME_LOSS')
    need(f['code']=='TESTER_DROPPED_NATIVE_TERMINATOR' and f['first_missing']=='HOST_RX_TERMINATOR' and
         f['attempt']=='lambda_adc6' and f['observation_after_loss']=='UNKNOWN' and f['client_status']=='inter-byte timeout','STRICT_FRESHNESS_NEGATIVE')
    c=copy_ok['rows'][87];prior=[y for y in x['rows'] if y['job']==O2][-1]
    need(c['job']==O2 and c['raw']==777 and prior['raw']==800 and f['tick']==c['response_tick'],'THE_RESET_VALUE_IS_NOT_REPLACED_WITH_OLD_800')
    need([(v['job'],v['seq'],v['response_tick'],v['raw']) for v in x['rows']]==
         [(v['job'],v['seq'],v['response_tick'],v['raw']) for v in copy_ok['rows'][:87]],'SAME_PREFIX_ONLY_IN_CURRENT_TEST')
    return s

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('output',type=pathlib.Path)
    p.add_argument('--quick',action='store_true')
    a=p.parse_args();out=a.output.resolve();stage();out.mkdir(mode=0o700,exist_ok=False)
    start=time.monotonic();results={}; state={};batch=secrets.token_hex(16)
    with tempfile.TemporaryDirectory(prefix='dme31-eight-stock-no-pc-') as root:
        exe, build=build_once(pathlib.Path(root))
        for role,mode in (TARGETS[:1] if a.quick else TARGETS):
            x=vm.single(out,role,exe,mode);results[role]=x
            s=signature(x); state[role]=s
            print(json.dumps({'case':role,**s},ensure_ascii=False),flush=True)
            if x['status']=='FAIL':break
            if mode=='fault':check_fault(x,results['step_A1'])
            else:check_complete(x,mode)
    status='FIRST_NEW_WAKE_OR_DIAGNOSTIC_GAP'
    if all(s['status'].startswith('PASS') for s in state.values()):
        status='PASS_EIGHT_QUICK_NOT_FULL_ACCEPTANCE' if a.quick else 'PASS_EIGHT_JOB_30S_WITH_FIXED_DIGITAL_WAKE'
    if status=='PASS_EIGHT_JOB_30S_WITH_FIXED_DIGITAL_WAKE':
        need(results['step_A1']==results['step_A2'],'TWO_FRESH_NATIVE_PROCESSES_BYTE_IDENTICAL')
        need({role:len(z['rows']) for role,z in results.items()}=={'step_A1':120,'step_A2':120,'constant_IAT_ECT_ADC6':120,'drop_ADC6_return_terminator':87},'CONTROL_AND_FAULT_COUNTS')
    source_state={}
    run_ids=set()
    for key,z in results.items():
        d=out/key; h=SHA((d/'run.json').read_bytes()); w=SHA((d/'wire30.csv').read_bytes())
        u=SHA(('\0'.join([batch,key,h,w,z['tape_sha256'],vm.ROM,vm.MASK,vm.PRG])).encode())
        need(u not in run_ids,'ALL_PROCESSES_HAVE_DISTINCT_RUN_IDENTITY');run_ids.add(u)
        source_state[key]={'session_sha256':u,'native_capture_sha256':h,'wire_sha256':w,'input_tape_sha256':z['tape_sha256'],
                           'diagnostic_csv_sha256':SHA((d/'diagnostic30.csv').read_bytes()),'native_observation_sha256':SHA((d/'native_stderr.txt').read_bytes()),**state[key]}
    receipt={'status':status,'scope':'UNCHANGED_STOCK_VIRTUAL_DME31_READ_ONLY','startup':'PUBLISHED_FIXED_TIME_DIGITAL_WAKE; NO PC OR LIVE GUEST STATE STEERING',
             'wake_predecessor_sha256':WAKE_PREDECESSOR_SHA,'wake_start_model_tick':WAKE_TICK,'wake_logic':'continuous virtual signal; remains at defined idle after stop',
             'base_model_pins':vm.VM_PIN,'normal_prg_sha256':vm.PRG,'tested_jobs':8,'normal_prg_catalog_total':34,
             'physical_ADS_K_L':'NOT_PROVEN','physical_sessions':0,'ediabas_prg_executed':False,'windows':'NOT_RUN','gui':'NOT_RUN',
             'boot':'new model process and reset in each case','build':build,'batch':batch,
             'scope_clock':'8e6 normalized ticks per MODEL second only','runner_sha256':SHA(pathlib.Path(__file__).read_bytes()),
             'elapsed_wall_seconds':round(time.monotonic()-start,2),'runs':source_state}
    (out/'receipt.json').write_bytes(J(receipt))
    print(json.dumps({'status':status,'receipt_sha256':SHA((out/'receipt.json').read_bytes()),'build_source_sha256':build['built_host_source_sha256'],
                      'first_case_sha':source_state['step_A1']['native_capture_sha256']}))
    if not status.startswith('PASS'):sys.exit(3)
if __name__=='__main__':main()
