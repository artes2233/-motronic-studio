#!/usr/bin/env python3
"""Seven allowlisted read-only DME31 parameters on the exact local VM30 stock emulator."""
from __future__ import annotations
from collections import Counter
from decimal import Decimal
from types import MappingProxyType
from pathlib import Path
import argparse,csv,hashlib,json,os,resource,secrets,subprocess,sys,threading,time
from tempfile import TemporaryDirectory

from dme31 import Query, Value
from normal_profile import NormalDME31, META
import drive

ROOT=Path(__file__).resolve().parent
WIN=20_000_000; SPAN=240_000_000; END=260_000_000; STEP=2_000_000; HZ=8_000_000; COUNT=120
ROM='57302f5be00760fae50a1a4e033a19ba7206b0709201f44d5e21f086f4536822'
MASK='5923ed1baf97bf52dcd9b01f62e9414239412af846ad310ae63c539a473e61b8'
PRG='e92eeb2b994374e2b6621f5ae73211724488f38ccac21206eea9a2353e5ee47b'
MAIN='4f326ef067274db1a555c48f25909b91d5094bf04fda5893125308eda9ae9399'
VM_PIN={'ecu.cpp':'ac22e5b33240d04ef9055bc3d586949500c7c6ee051e8536b27baf096aa32c3e',
        'core58.inc':'9b187a44bfdc9a9ef85ead280b9c55b713756470071bd056a277cbcff9e7c963',
        'board.inc':'43dccd6ef6a438e6463002542cb2c17f35a0d325111331a8c3b0534151f07a9b',
        'dme31.py':'557fe875bbfe8514fabee9ee1e8a5ef42fac7e1dadd2359a0fdcfd0bc54407ef',
        'normal_profile.py':'d72be4f2b61a0b1dd2331340d5ff671719a888ab1e0e2f577cf240710c520891',
        'normal_dme31.json':'fdfaf316ae5ef8a31e0e59ce77fb63403aed41e9385a45f83698edb91124cf60',
        '7951.bin':ROM, 'mask.bin':MASK}
KEYS={
 'speed_display':('STATUS_MOTORDREHZAHL','rCD','rpm_display',None),
 'ect_selector8':('STATUS_MOTORTEMPERATUR','raw','display','MUX1'),
 'hlm_adc0':('STATUS_LMM_VOLT','adc0','hlm_display','ADC0'),
 'tps_adc2':('STATUS_DKP_VOLT','raw','display','ADC2'),
 'ubatt_adc3':('STATUS_UBATT','raw','display','ADC3'),
 'ignition_ae':('STATUS_ZUENDWINKEL','raw','display',None),
 'lambda_adc6':('STATUS_L_SONDE','raw','display','ADC6')}
BASE={'ADC0':400,'ADC2':333,'ADC3':444,'ADC6':777,'MUX1':852}
# Each change is separated from every other input and falls in the pause between requests.
PLAN=((12,'ADC0',720),(28,'ADC0',400),(32,'MUX1',710),(48,'MUX1',852),(52,'ADC2',590),(66,'ADC2',333),
      (68,'ADC3',740),(80,'ADC3',444),(82,'ADC6',650),(96,'ADC6',800),(108,'ADC6',777))
DEAD_SLOT=111  # Late transfer-only negative: the native ECU produces a complete response; host misses terminator.
ENV={'LC_ALL':'C','PATH':os.getenv('PATH',os.defpath)}

def sha(x):return hashlib.sha256(x).hexdigest()
def ck(b,msg):
    if not b:raise ValueError(msg)
def dump(o):
    return (json.dumps(o,ensure_ascii=True,separators=(',',':'),sort_keys=True)+'\n').encode('ascii')
def read_path(p,size):
    ck(p.is_file() and 0<p.stat().st_size<=size,'BOUND '+p.name)
    return p.read_bytes()
def wire_byte(b):
    ck(type(b) is int and 0<=b<256,'WIRE_OCTET')
    return b

class LocalStatus(NormalDME31):
    queries=MappingProxyType({**{k:NormalDME31.queries[k] for k in KEYS if k!='lambda_adc6'},'lambda_adc6':Query(8,6,2,0xfb)})
    def decode(self,key,payload):
        if key!='lambda_adc6':return super().decode(key,payload)
        ck(len(payload)==2,'L_SONDE_PAYLOAD_LENGTH')
        u=int.from_bytes(payload,'big')
        ck(0<=u<=1023,'L_SONDE_RAW10_RANGE')
        return {'raw':Value(u,'RAW10','virtual stock L_Sonde sample'),
                'display':Value(Decimal(u)*Decimal('0.00125'),'V','DIOLUM display only, not measured voltage')}

def pins():
    for n,s in VM_PIN.items():
        ck(sha(read_path(ROOT/n,500_000))==s,'PIN '+n)
    ck(META['sha256']==PRG,'DME_NORMAL_ONLY')
    from run_dme31_virtual import load_job
    j=load_job(read_path(ROOT/'DME31.prg',125_000))
    ck(sha((ROOT/'DME31.prg').read_bytes())==PRG and j['selector']==6,'RAW10_NAMED_PRG')
    return j

def make_tape(out,is_control):
    before=drive.phases
    try:
        drive.phases=[(s,3000,a,b,c,d) for s,_,a,b,c,d in before]
        drive.generate(out)
    finally:drive.phases=before
    old=[]
    for L in out.read_text().splitlines():
        t,k,i,v=L.split(';');t=int(t);i=int(i);v=int(v)
        if t>=WIN and k in ('ADC','MUX'):continue
        ck(k in ('BOARD','P23','HSI','ADC','MUX'),'ONLY_PASSIVE_PERIPHERAL_INPUTS')
        old.append((t,k,i,v))
    old.append((WIN,'MUX',1,852))
    events=[]
    for slot,k,raw in PLAN:
        if is_control and k=='ADC6':continue
        t=WIN+slot*STEP+1_600_000
        a,i=k[:3],int(k[3:])
        old.append((t,a,i,raw));events.append({'tick':t,'input':k,'raw':raw})
    lines=sorted(old,key=lambda x:x[0])
    out.write_text(''.join(f'{t};{k};{i};{v}\n' for t,k,i,v in lines))
    return events

def limits():
    resource.setrlimit(resource.RLIMIT_CPU,(32,32))
    resource.setrlimit(resource.RLIMIT_AS,(768*1024*1024,768*1024*1024))
    resource.setrlimit(resource.RLIMIT_FSIZE,(8*1024*1024,8*1024*1024))

def parse_views(rows,wire,events,closed):
    markers=[i for i,x in enumerate(wire) if x[3]>3200]
    ck(len(rows)==COUNT and len(markers)==COUNT+1,'NATIVE_CLOSE_OR_REPLY_COUNT')
    a, prev=BASE.copy(), -1
    for j,z in enumerate(rows):
        start,stop=markers[j:j+2]
        t=wire[start][0]+wire[start][3]; key=list(KEYS)[j%len(KEYS)]
        desc=KEYS[key]
        req=bytes(x[2] for x in wire[start:stop-5]); ans=bytes(x[1] for x in wire[stop-5:stop+1])
        ck(t==WIN+j*STEP and t<z['response_tick']<t+STEP and z['response_tick']==wire[stop][0] and z['response_tick']>prev,'EXACT_REQUEST_RESPONSE_TIME')
        q=LocalStatus.queries[key]
        ck(req[1]==2*j+2 and req[0]+1==len(req) and req[2]==q.command and req[-1]==3,'EXACT_QUERY_SEQUENCE')
        if q.command==8: ck(len(req)==5 and req[3]==q.addr,'EXACT_NAMED_ADC_SOURCE')
        else: ck(len(req)==7 and int.from_bytes(req[4:6],'big')==q.addr and req[3]==q.size,'EXACT_NAMED_STATUS_SOURCE')
        ck(ans==bytes((5,2*j+3,q.reply))+bytes.fromhex(z['payload_hex'])+b'\3','EXACT_STOCK_REPLY')
        ck(all(wire[start+1+i][1]==x^255 for i,x in enumerate(req[:-1])) and all(wire[stop-5+i][2]==x^255 for i,x in enumerate(ans[:-1])),'EXACT_BYTE_COMPLEMENTS')
        for x in events:
            if x['tick']<=t:a[x['input']]=x['raw']
        wanted=desc[3]
        if wanted:
            ck(not any(t<e['tick']<=z['response_tick'] and e['input']==wanted for e in events),'INPUT_CROSSES_OBSERVATION_WINDOW')
            ck(a[wanted]==z['raw'],'DIRECT_PERIPHERAL_RAW_MISMATCH '+key)
        z.update({'request_tick':t,'request_s':(t-WIN)/HZ,'response_s':(z['response_tick']-WIN)/HZ,
                  'request_hex':req.hex(' '),'response_hex':ans.hex(' '),'input':wanted,
                  'expected_raw':a[wanted] if wanted else None,'joint_wire':{'from_row':start+2,'to_row':stop+2}})
        prev=z['response_tick']
    close_start=markers[-1]
    ck(wire[close_start][0]+wire[close_start][3]==END and closed>wire[-1][0]>=END,'MODEL_PEER_CLOSED_AFTER_LAST_ACK')
    ck([x[1] for x in wire[:3]]==[0x55,0,0x81] and bytes(x[1] for x in wire[6:16])==b'5040021620','ACTUAL_MODELED_STOCK_IDENT')

def single(out,tag,exe,mode):
    d=out/tag;d.mkdir()
    tape=d/'input_tape.csv';events=make_tape(tape,mode=='control')
    received=[];wire=[];tx=[];fence=object();identity=None;close_tick=None;failure=None
    profile=LocalStatus(tx.append,first_timeout=19000000,inter_timeout=600000,profile='bosch_405_verified_family')
    profile.begin_observed_wake(0,fence,idle_confirmed=True)
    with (d/'native_stderr.txt').open('w+') as err:
        proc=subprocess.Popen([str(exe),str(tape)],text=True,stdin=subprocess.PIPE,stdout=subprocess.PIPE,stderr=err,cwd=ROOT,env=ENV,preexec_fn=limits)
        timer=threading.Timer(45,proc.kill);timer.start()
        try:
            for line in proc.stdout:
                t,b=line.split()
                if t=='CLOSED':
                    ck(len(received)==COUNT and proc.wait(timeout=2)==0,'NATIVE_PEER_CLOSE_WITH_INCOMPLETE_RESPONSES')
                    close_tick=int(b);break
                t=int(t);b=wire_byte(int(b));tx.clear()
                ck(t>=0 and (not wire or t>wire[-1][0]),'NATIVE_WIRE_ORDER')
                if mode=='fault' and len(received)==DEAD_SLOT and profile.state=='ANSWER' and profile.buf and len(profile.buf)==profile.buf[0] and b==3:
                    # Deliberately drop the native terminator in the local receive adapter, never replace it.
                    wire.append([t,b,-1,0])
                    deadline=profile.deadline; ck(deadline is not None and t<=deadline,'FAULT_ON_LIVE_FRAME')
                    key=profile.active_key; profile.tick(deadline)
                    quality,value=profile.observation(deadline,key,max_age=0)
                    ck(profile.state=='FENCED' and quality=='UNKNOWN' and value is None,'INCOMPLETE_REPLY_MUST_INVALIDATE_VALUE')
                    failure={'code':'TESTER_DROPPED_NATIVE_TERMINATOR','first_missing':'HOST_RX_TERMINATOR',
                             'native_had_byte':True,'stop_count':len(received),'attempt':key,'tick':t,
                             'deadline':deadline,'client_status':profile.why,'observation_after_loss':quality}
                    break
                if profile.state=='FENCED':
                    wire.append([t,b,-1,0]);print(-1,3200,0,file=proc.stdin,flush=True);continue
                profile.receive(t,b,fence)
                if profile.identity is not None and identity is None:identity=profile.identity.hex()
                ck(not(profile.state=='FENCED' and not (len(received)==COUNT and tx==[3] and profile.why.startswith('close sent'))),'HOST_FENCE '+str(profile.why))
                delay=3200;finish=0
                if profile.state=='READY':
                    if profile.completed:
                        key=profile.active_key; spec=KEYS[key]
                        q,o=profile.observation(t,key,max_age=0)
                        ck(q=='FRESH' and o.received==t and o.epoch==1,'ACCEPT_ONLY_CURRENT_NATIVE_VALUE')
                        v=o.values[spec[2]]
                        received.append({'job':spec[0],'response_tick':t,'epoch':o.epoch,'seq':profile.seq-1,
                            'payload_hex':o.payload.hex(),'raw':o.values[spec[1]].value,'display':str(v.value),
                            'display_unit':v.unit,'use':'DIAGNOSTIC_DISPLAY_ONLY'})
                    delay=WIN+len(received)*STEP-t
                    ck(delay>=3200,'MISSED_SCHEDULE')
                    if len(received)==COUNT: ck(profile.request_close(t),'CLOSE_REFUSED')
                    else: ck(profile.request_read(t,list(KEYS)[len(received)%len(KEYS)]),'READ_REFUSED')
                if profile.state=='FENCED':finish=1
                ck(len(tx)<=1,'NO_RAW_SEND_PATH')
                v=tx[0] if tx else -1
                wire.append([t,b,v,delay if tx else 0]);print(v,delay,finish,file=proc.stdin,flush=True)
            if close_tick is None and failure is None:
                failure={'code':'VM_STOPPED_BEFORE_PEER_CLOSE','status':proc.poll(),'last_t':wire[-1][0] if wire else None,
                         'host_state':profile.state,'attempt':profile.active_key,'after_valid_responses':len(received)}
        except (ValueError,RuntimeError,subprocess.SubprocessError, BrokenPipeError) as ex:
            failure={'code':'TRANSPORT_OR_INVARIANT_FAILED','detail':str(ex),'host_state':profile.state,
                     'attempt':profile.active_key,'last_t':wire[-1][0] if wire else None,'after_valid_responses':len(received)}
        finally:
            timer.cancel()
            if proc.poll() is None:proc.kill()
            proc.wait(timeout=5);proc.stdout.close();proc.stdin.close()
    status='PASS'
    if failure: status='PASS_FAIL_CLOSED' if failure['code']=='TESTER_DROPPED_NATIVE_TERMINATOR' else 'FAIL'
    elif close_tick is not None:
        try: parse_views(received,wire,events,close_tick)
        except ValueError as ex:status='FAIL';failure={'code':'EXACT_CAPTURE_VALIDATION','detail':str(ex)}
    core={'status':status,'failure':failure,'tape_sha256':sha(tape.read_bytes()),'identity_debug':identity,'close_tick':close_tick,
          'virtual_window':[WIN,END],'model_nominal_ticks_per_second':HZ,'events':events,'rows':received,'wire':wire}
    (d/'run.json').write_bytes(dump(core))
    with (d/'wire30.csv').open('w',newline='') as f:
        w=csv.writer(f);w.writerow(('ecu_byte_end_tick','ecu_byte_decimal','client_byte_decimal_or_none','delay_ticks'));w.writerows(wire)
    with (d/'diagnostic30.csv').open('w',newline='') as f:
        fields=('job','epoch','seq','request_s','response_s','request_tick','response_tick','request_hex','response_hex',
                'raw','display','display_unit','input','expected_raw','use')
        w=csv.DictWriter(f,fieldnames=fields,extrasaction='ignore');w.writeheader();w.writerows(received)
    return core

def main():
    a=argparse.ArgumentParser()
    a.add_argument('output',type=Path);a.add_argument('--quick',action='store_true',help='one treatment for developer check')
    args=a.parse_args();out=args.output.resolve()
    job=pins();out.mkdir(mode=0o700,exist_ok=False)
    total={}
    clock=time.monotonic()
    with TemporaryDirectory(prefix='motronic-vm30-seven-') as w:
        exe=Path(w)/'ecu'
        subprocess.run(['g++','-O2','-std=c++17','-fwrapv',ROOT/'ecu.cpp','-o',exe],cwd=ROOT,env=ENV,timeout=35,capture_output=True,check=True)
        for name,mod in ([('step_A1','treatment')] if args.quick else [('step_A1','treatment'),('step_A2','treatment'),('constant_ADC6','control'),('dropped_rx_terminator','fault')]):
            z=single(out,name,exe,mod); total[name]=z
            print(json.dumps({'case':name,'status':z['status'],'rows':len(z['rows']),'wire_bytes':len(z['wire']),
                  'close_tick':z['close_tick'],'failure':z['failure'],'raw_L_SONDE':sorted({x['raw'] for x in z['rows'] if x['job']=='STATUS_L_SONDE'})}),flush=True)
            if z['status']=='FAIL':break
    status='PASS_VM30_SEVEN_NAMED_STOCK_JOBS' if all(x['status'].startswith('PASS') for x in total.values()) else 'FIRST_GAP_PRESERVED'
    if len(total)==4 and status.startswith('PASS'):
        ck(total['step_A1']==total['step_A2'],'SECOND_NATIVE_PROCESS_BYTE_PARITY')
        ck(total['step_A1']['tape_sha256']!=total['constant_ADC6']['tape_sha256'],'SEPARATE_CONTROL_TAPE')
        ck({r['raw'] for r in total['constant_ADC6']['rows'] if r['job']=='STATUS_L_SONDE'}=={777},'CONTROL_CONSTANT_L_SONDE')
        ck({r['raw'] for r in total['step_A1']['rows'] if r['job']=='STATUS_L_SONDE'}=={650,777,800},'TREATMENT_L_SONDE_THREE_LEVELS')
        ck(len(total['dropped_rx_terminator']['rows'])==DEAD_SLOT and total['dropped_rx_terminator']['close_tick'] is None,'NO_FALSE_ACKNOWLEDGED_PEER_CLOSE')
    if len(total)<4 and status.startswith('PASS'):status='PASS_SINGLE_TRIAL_NOT_RELEASE'
    report={'status':status,'pins':VM_PIN,'normal_prg_sha256':PRG,'base_vm30_archive_sha256':MAIN,'lambda_job':job,
            'startup':'SYNTHETIC_PC_SYNCHRONIZED_WAKE_IN_VM30; NOT ADS K+L',
            'boot':'new native process resets and runs unchanged stock B25/7951',
            'verification_count':len(total),'gui':'NOT_RUN','physical_sessions':0,'physical_units':'NOT_PROVEN','ediabas_prg_executed':False,
            'session_batch':secrets.token_hex(16),'runner_sha256':sha(Path(__file__).read_bytes()),
            'runs':{k:{'result_sha256':sha((out/k/'run.json').read_bytes()),'status':x['status'],'n':len(x['rows']),'close_tick':x['close_tick']} for k,x in total.items()},
            'native_wall_seconds':round(time.monotonic()-clock,3)}
    (out/'receipt.json').write_bytes(dump(report))
    print(json.dumps(report,ensure_ascii=False))
    if not status.startswith('PASS'):sys.exit(3)

if __name__=='__main__':main()
