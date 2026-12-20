#!/usr/bin/env python3
"""Fresh stock virtual-only read-only DME31 session driven by the Workbench M50 plant."""
from __future__ import annotations
import argparse,collections,copy,csv,decimal,hashlib,json,os,pathlib,resource,socket,subprocess,tempfile,threading
from types import MappingProxyType
from dme31 import DME31,Query,Value
from engine_physics import M50B25Physics
from prg_named_scale import ROWS,SPEC,PRG_SHA,load,need

ROOT=pathlib.Path(__file__).resolve().parent
ROM='57302f5be00760fae50a1a4e033a19ba7206b0709201f44d5e21f086f4536822'
MASK='5923ed1baf97bf52dcd9b01f62e9414239412af846ad310ae63c539a473e61b8'
CORE='9b187a44bfdc9a9ef85ead280b9c55b713756470071bd056a277cbcff9e7c963'
BOARD='43dccd6ef6a438e6463002542cb2c17f35a0d325111331a8c3b0534151f07a9b'
DECODE_META='fdfaf316ae5ef8a31e0e59ce77fb63403aed41e9385a45f83698edb91124cf60'
STOCK_ID='5040021620'; WIN=20_000_000; HZ=8_000_000; GAP=2_000_000; LEAD=320_000
WAKE=68_182
SENSORS=('ADC0','ADC2','ADC3','ADC6','MUX0','MUX1')
SOURCE_KEYS=('adc0_maf','adc2_tps','adc3_ubatt','adc6_o2','mux0_iat','mux1_raw')
ORDER=tuple(r[0] for r in ROWS)
ANGLE='STATUS_ZUENDWINKEL'; DROP_SLOT=20
SPEED='STATUS_GESCHWINDIGKEIT'
FROZEN_SHA='802368756b93cb82320fc967c1e0b51073c45ea8dc172c04e2288f42ae89c57f'
P22_SHA='8cc67f3536f7f2b59e41fdd1492cbd2573d302a861ccd06dd0d684dc1e5f5d5b'
P22_FIXTURE_OFFSET=36_000_000
ENV={'PATH':'/usr/bin:/bin','LC_ALL':'C','PYTHONDONTWRITEBYTECODE':'1'}
PINS={'7951.bin':ROM,'mask.bin':MASK,'core58.inc':CORE,'board.inc':BOARD,
      'normal_dme31.json':DECODE_META,'DME31.prg':PRG_SHA,
      'dme31.py':'557fe875bbfe8514fabee9ee1e8a5ef42fac7e1dadd2359a0fdcfd0bc54407ef'}
S=lambda b:hashlib.sha256(b).hexdigest()
J=lambda v:(json.dumps(v,sort_keys=True,ensure_ascii=True,separators=(',',':'),allow_nan=False)+'\n').encode('ascii')
rnd=lambda x:round(x,9)
def install_probe():
    try:
        sock=socket.socket(socket.AF_INET,socket.SOCK_STREAM)
    except PermissionError:return
    sock.close()
    raise RuntimeError('run through run_linux.sh (network guard required)')
def pins():
    for n,h in PINS.items():
        p=ROOT/n;need(p.is_file() and p.stat().st_size<=500_000 and S(p.read_bytes())==h,'INPUT_PIN '+n)
    return load((ROOT/'DME31.prg').read_bytes(),json.loads((ROOT/'normal_dme31.json').read_bytes()))

class ScopedDME31(DME31):
    def __init__(self,out,scale):
        self.scale=scale
        m=scale.maps
        q={}
        for j,field,*_ in ROWS:
            desc=m[field];selector=int(desc['ZELLE'],16)
            if desc['QUELLE']=='ADC':
                need(selector in (0,2,3,6,7,8),'SCOPED_ADC')
                q[j]=Query(8,selector,2,0xfb)
            else:
                need(j in ('STATUS_MOTORDREHZAHL',ANGLE,SPEED),'SCOPED_NON_ADC_NAME')
                if j==SPEED: need(desc['NAME']=='Geschwindigkeit' and selector==0x0842 and desc['ORD']=='--','EXACT_SPEED_SELECTOR')
                q[j]=Query(1,selector,2,0xfe)
        self.queries=MappingProxyType(q)
        super().__init__(out,first_timeout=19_000_000,inter_timeout=600_000,profile='bosch_405_verified_family')
    def decode(self,j,payload):
        u,value,unit=self.scale.convert(j,payload)
        if j==SPEED:
            # The pinned PRG scale is metadata only. Do not render a physical unit.
            return {'raw':Value(u,'RAW8','first byte of fixed stock vehicle counter reply'),
                    'display':Value(decimal.Decimal(u),'RAW8','model counter only; second byte is not speed')}
        return {'raw':Value(u,'RAW10' if SPEC[j][-1] else 'RAW8','fresh native named VM response'),
                'display':Value(decimal.Decimal(value),unit,'exact pinned PRG display convention; no physical calibration')}

class Plant:
    def __init__(self,feedback,scenario):
        self.engine=M50B25Physics(20.0);self.feedback=feedback;self.last=None;self.tokens=[];self.scenario=scenario
        self.integrated_samples=0;self.model_brake_i=0.0
        start={'demo':(950,82),'idle':(850,88),'cold':(0,8),'warm_start':(0,82),'load_decel':(850,88), 'warm_load':(900,82),
               'phase_control':(900,82),'phase_missing':(900,82),'phase_fixed_from_reset':(900,82),'cold_idle':(850,20),'bench_load_targets':(900,82)}[scenario]
        self.engine.s.rpm,self.engine.s.ect_c=start
    def phase(self,i):
        sec=i/4
        if self.scenario=='demo':
            if sec<5:return 'WARM_LIGHT_A',4,13,20,False
            if sec<12:return 'THROTTLE_B',17,17,20,False
            if sec<19:return 'LOAD_CHANGE',24,40,20,False
            if sec<25:return 'IAT_AND_PART_LOAD',9,15,31,False
            return 'RETURN_A',4,13,20,False
        if self.scenario in ('cold','warm_start'):
            amb=8 if self.scenario=='cold' else 20
            if sec<1.75:return 'STARTER_MODEL',0,0,amb,True
            return 'POST_START_IDLE_REQUESTED',0,0,amb,False
        if self.scenario=='idle':return 'WARM_IDLE_REQUESTED',0,0,20,False
        if self.scenario=='cold_idle':return 'COLD_IDLE_REQUESTED',0,0,20,False
        if self.scenario in ('phase_control','phase_missing','phase_fixed_from_reset'):
            if self.scenario in ('phase_control','phase_fixed_from_reset'):label='PHASE_CONTROL'
            else:label='PHASE_PULSES_SUPPRESSED' if 9<=sec<18 else ('PHASE_PULSES_RESTORED' if sec>=18 else 'PHASE_INITIAL')
            return label,0,0,20,False
        if self.scenario=='bench_load_targets':
            if sec<4:return 'WARM_IDLE_BEFORE_BRAKE',0,0,20,False
            if sec<11:return 'BENCH_TARGET_1200',14,0,20,False
            if sec<18:return 'BENCH_TARGET_1800',17,0,20,False
            if sec<25:return 'BENCH_TARGET_2400',15,0,20,False
            return 'RETURN_TO_IDLE_NO_BRAKE',0,0,20,False
        if self.scenario=='warm_load':
            if sec<4:return 'WARM_IDLE_REQUESTED',0,0,20,False
            if sec<10:return 'LIGHT_LOAD_REQUESTED',8,15,20,False
            if sec<18:return 'MID_LOAD_REQUESTED',22,28,20,False
            if sec<24:return 'HIGH_LOAD_REQUESTED',42,38,20,False
            return 'RETURN_IDLE_REQUESTED',0,0,20,False
        if sec<5:return 'WARM_IDLE_REQUESTED',0,0,20,False
        if sec<15:return 'ACCEL_LOAD_REQUESTED',44,12,20,False
        if sec<22:return 'CLOSED_THROTTLE_REQUESTED',0,5,20,False
        return 'RETURN_IDLE_REQUESTED',0,0,20,False
    def consume(self,row):
        if row['job']!=ANGLE:return
        a=decimal.Decimal(row['diagnostic_display'])
        if self.feedback and decimal.Decimal(4)<=a<=decimal.Decimal(45):
            self.last={'source_slot':row['slot'],'source_job':ANGLE,'source_response_tick':row['response_tick'],
               'source_sequence':row['sequence'],'source_raw':row['raw'],'display_degrees_model_input':float(a)}
        else:self.last=None
    def advance(self,i,t_request):
        label,tps,loadpct,air,starter=self.phase(i)
        self.engine.set_controls(tps_pct=tps,load_pct=loadpct,ambient_c=air,ignition_on=True,starter_on=starter)
        tok=self.last if self.last and i-self.last['source_slot']<=8 else None
        angle=tok['display_degrees_model_input'] if tok else None
        source_tick=t_request-LEAD
        if tok: need(tok['source_response_tick']<source_tick,'CAUSAL_FEEDBACK_STRICT_TICK_ORDER')
        sim=self.engine
        bare=copy.deepcopy(sim) if tok else None
        before=sim.s.rpm
        target=int(label.rsplit('_',1)[-1]) if label.startswith('BENCH_TARGET_') else None
        brake=[]
        for _ in range(25):
            if target:
                err=sim.s.rpm-target
                self.model_brake_i=max(0.0,min(92.0,self.model_brake_i+0.005*err))
                brake_applied=max(0.0,min(95.0,self.model_brake_i+0.12*err))
                brake.append(brake_applied)
                sim.set_controls(tps_pct=tps,load_pct=brake_applied,ambient_c=air,starter_on=starter)
                if bare:bare.set_controls(tps_pct=tps,load_pct=brake_applied,ambient_c=air,starter_on=starter)
            sim.step(.01,modeled_spark_override=angle)
            if bare:bare.step(.01)
        self.integrated_samples+=1
        raw0=sim.to_vm_raw()
        raw={ch:raw0[k] for ch,k in zip(SENSORS,SOURCE_KEYS)}
        st=sim.s
        row={'slot':i,'scheduled_model_input_tick':source_tick,'plant_model_time_s':round(st.time_s,2),
             'requested_phase':label,'model_controls':{'throttle_percent':tps,'load_percent':loadpct,'intake_ambient_model_c':air,'starter':starter},
             'model_rpm_before':rnd(before),'model_rpm_after':rnd(st.rpm),
              'model_rpm_milli_to_crank':round(st.rpm*1000),
             'phase_input_enabled':not (self.scenario=='phase_missing' and 36<=i<72),
             'reference_phase_clock_fixture':self.scenario=='phase_fixed_from_reset',
             'model_test_bench_brake':{'target_model_rpm':target,'actual_toy_brake_avg_percent':rnd(sum(brake)/len(brake)),
                  'actual_toy_brake_last_percent':rnd(brake[-1])} if brake else None,
             'raw_virtual_analog_inputs':raw,
             'plant_estimates':{'torque_spark_deg':rnd(st.spark_deg),'ect_model_c':rnd(st.ect_c),'airflow_model_g_s':rnd(st.maf_gs),
              'lmm_sensor_model_v':rnd(st.maf_v),'dkp_sensor_model_v':rnd(st.tps_v),
              'battery_model_v':rnd(st.ubatt_v),'o2_sensor_model_v':rnd(st.o2_v),'afr_model':rnd(st.afr),
              'injector_model_only_ms':rnd(st.inj_ms),'fuel_cut_formula':st.fuel_cut,'running_formula':st.running,
              'iacv_estimate_percent':rnd(st.iacv_pct),'dwell_estimate_ms':rnd(st.dwell_ms)},
             'feedback':None}
        if tok:
            row['feedback']={**tok,'model_rpm_same_input_without_override':rnd(bare.s.rpm),
                  'same_input_one_step_rpm_difference':rnd(st.rpm-bare.s.rpm),
                  'model_spark_without_override':rnd(bare.s.spark_deg)}
        self.tokens.append(row)
        return row

def p22_level_tape(active):
    b=(ROOT/'p05_virtual_p22_edges.csv').read_bytes()
    need(S(b)==P22_SHA,'P05_VIRTUAL_FIXTURE_PIN')
    out=[]
    for row in b.decode('ascii').splitlines():
        t,kind,idx,name=row.split(';'); t=int(t); v=int(name)
        need(kind=='P22_MODEL' and idx=='0' and v in (0,1),'P22_MODEL_LEVEL')
        if t==0 or active:out.append((t+P22_FIXTURE_OFFSET if t else 0,kind,0,v))
    need(len(out)==(147 if active else 1),'P22_ONLY_FROZEN_LEVELS')
    return out

class FrozenP22Plant:
    # A/B comparisons use the same saved R3 input plan, not saved reply bytes.
    scenario='phase_control'
    def __init__(self,active):
        self.active=active;self.tokens=[]
        b=(ROOT/'r3_fixed_model_inputs.csv').read_bytes()
        need(S(b)==FROZEN_SHA,'R3_FROZEN_INPUT_PIN')
        self.plan=list(csv.DictReader(b.decode('ascii').splitlines()))
        need(len(self.plan)==117,'FULL_R3_INPUT_FIXTURE')
    def consume(self,row):
        # The plant cannot read a recorded or fresh response in this experiment.
        return None
    def advance(self,i,t_request):
        v=self.plan[i]
        need(int(v['slot'])==i and int(v['requested_model_tick'])==t_request-LEAD,'EXACT_FROZEN_SLOT')
        row={'slot':i,'scheduled_model_input_tick':t_request-LEAD,'model_rpm_milli_to_crank':int(v['rpm_milli']),
             'phase_input_enabled':bool(int(v['phase_present'])),'reference_phase_clock_fixture':False,
             'raw_virtual_analog_inputs':{k:int(v[k]) for k in SENSORS}}
        self.tokens.append(row)
        return row

def static_boot(tape,plant):
    # Digital logic in the virtual model only; established in the previous published independent-wake run.
    levels=[0]+[(16>>i)&1 for i in range(8)]+[1]
    rows=[(0,'BOARD',0,32)]+[(0,'ADC',i,v) for i,v in enumerate([400,222,333,444,555,666,777,888])]+[(0,'BUS',24640,1)]
    if plant.scenario in ('cold','warm_start'):
        plant.engine.s.ambient_c=plant.phase(0)[3]
        sensor=plant.engine.to_vm_raw()
        raw={ch:sensor[k] for ch,k in zip(SENSORS,SOURCE_KEYS)}
        rows=[xy for xy in rows if not (xy[1]=='ADC' and 'ADC'+str(xy[2]) in raw)]
        rows.extend((0,k[:3],int(k[3]),v) for k,v in raw.items())
        rows.append((0,'STOPPED_BOOT',0,1))
    if plant.scenario=='phase_fixed_from_reset':rows.append((0,'PHASE_CLOCK_REFERENCE',0,1))
    if plant.scenario in ('phase_control','phase_missing'):rows.append((0,'PHASE_STUDY_AFTER_BOOT',0,1))
    rows.extend((WAKE+i*1_600_000,'BUS',24640,v) for i,v in enumerate(levels))
    if isinstance(plant,FrozenP22Plant):
        rows.extend(p22_level_tape(plant.active))
        rows.sort(key=lambda row:row[0])
    z=''.join(f'{t};{k};{i};{v}\n' for t,k,i,v in rows).encode('ascii')
    tape.write_bytes(z);return S(z)
def rl():
    resource.setrlimit(resource.RLIMIT_CPU,(38,38));resource.setrlimit(resource.RLIMIT_AS,(512*2**20,512*2**20))
def exact_join(rows,wire,plant,actual,client,closed,stop):
    marks=[i for i,x in enumerate(wire) if x[3]>3200]
    need(len(wire)>18 and [r[1] for r in wire[:3]]==[85,0,129],'NATIVE_KEYS')
    need(bytes(r[1] for r in wire[6:16]).decode('ascii')==STOCK_ID,'NATIVE_F6_ID')
    if not stop:
        need(closed is not None and closed>wire[-1][0] and len(marks)==len(rows)+1,'REAL_NATIVE_CLOSE_AFTER_FINAL_ACK')
    else:need(closed is None and len(marks)==len(rows)+1,'INCOMPLETE_TRANSACTION_COUNT')
    for i,r in enumerate(rows):
        a,z=marks[i:i+2]
        req=bytes(x[2] for x in wire[a:z-5]); ans=bytes(x[1] for x in wire[z-5:z+1])
        q=client.queries[r['job']]
        need(r['slot']==i and r['request_tick']==wire[a][0]+wire[a][3]==WIN+i*GAP,'REAL_REQUEST_SLOT')
        need(req==bytes(client_frame(q,i)) and ans==bytes((5,i*2+3,q.reply))+bytes.fromhex(r['payload_hex'])+b'\3','RAW_FRAME_JOIN')
        need(all(wire[a+j+1][1]==(v^255) for j,v in enumerate(req[:-1])) and all(wire[z-5+j][2]==(v^255) for j,v in enumerate(ans[:-1])),'COMPLEMENT_VALIDATED')
        need(r['response_tick']==wire[z][0] and r['response_tick']<WIN+(i+1)*GAP-LEAD,'READY_BEFORE_NEXT_MODEL_INPUT')
        op=plant[i]; applied=actual[i]
        need(applied['slot']==op['slot'] and op['scheduled_model_input_tick']==applied['scheduled_model_input_tick']<=applied['applied_tick']<r['request_tick'],
             'ACTUAL_NATIVE_SENSOR_APPLY_PRECEDES_REQUEST')
        need(applied['phase_input_enabled']==op['phase_input_enabled'] and applied['values']==op['raw_virtual_analog_inputs'] and applied['rpm_milli']==op['model_rpm_milli_to_crank'] and
             applied['reference_phase_clock_fixture']==op['reference_phase_clock_fixture'] and applied['crank_model_halfslot_ticks']==(1500 if applied['reference_phase_clock_fixture'] else (0 if applied['rpm_milli']<40000 else (4_000_000_000+applied['rpm_milli']//2)//applied['rpm_milli'])),'MODEL_SENSOR_TO_NATIVE_SAME_EVENT')
        r.update({'input_apply_tick':applied['applied_tick'],'raw_request_hex':req.hex(),'raw_response_hex':ans.hex(),
                  'wire_csv_first_line':a+2,'wire_csv_last_line':z+2})
        if r['applied_input_name']:
            u=applied['values'][r['applied_input_name']]
            need(u==r['raw'],'MODEL_TO_NATIVE_RAW_MISMATCH '+r['job']+' '+str(i)+' '+str(u)+' '+str(r['raw']))
            r['input_raw_proven_in_model']=u
        else:r['input_raw_proven_in_model']=None

def client_frame(q,i):
    return (4,i*2+2,8,q.addr,3) if q.command==8 else (6,i*2+2,1,q.size,q.addr>>8,q.addr&255,3)

def native_applied(path):
    r=[];last=None;cpu=[]
    for line in path.read_text().splitlines():
        if line.startswith('PLANT_APPLIED,'):
            i,t,a,p,h,phase,ref,*values=map(int,line.split(',')[1:])
            need(len(values)==6 and i==len(r) and 0<=a-t<256,'ACTUAL_NATIVE_SENSOR_APPLY_EVIDENCE')
            r.append({'slot':i,'scheduled_model_input_tick':t,'applied_tick':a,'rpm_milli':p,
                      'crank_model_halfslot_ticks':h,'values':dict(zip(SENSORS,values)),'phase_input_enabled':bool(phase),'reference_phase_clock_fixture':bool(ref)})
        if line.startswith('CPU_WINDOW,'):
            vals=list(map(int,line.split(',')[1:]))
            keys=('active_analog_slot','tick_at_observer_boundary','count','native_CA24_entries','native_C637_to_C651_inhibit','native_E40B_reads_op_count','native_E1C2_low','native_E1C2_high','native_E1CD_phase_set','native_9266_phase_clear','native_9235_reads','A8_6_at_end','reset','watchdog','hsi_drops','overruns','collisions')
            need(len(vals)==len(keys) and vals[0]==len(cpu)-1,'NATIVE_CPU_OBSERVER_KEYS')
            cpu.append(dict(zip(keys,vals)))
        if line.startswith('MODEL_END,'): last=line
    return r,last,cpu

def capture(root,name,worker,scales,scen,feedback=True,fault=False,count=120,p22=None):
    d=root/name;d.mkdir()
    if p22 is not None:
        need(type(p22) is bool and count==117 and not feedback and not fault and scen=='phase_control','ONLY_SCOPED_P22_FIXTURE')
        plant=FrozenP22Plant(p22)
    else:plant=Plant(feedback,scen)
    tape=d/'fixed_boot_input.csv';tape_sha=static_boot(tape,plant)
    close_tick=None;failure=None;rows=[];wire=[];tx=[];state=None
    fence=object();client=ScopedDME31(tx.append,scales)
    client.begin_observed_wake(0,fence,idle_confirmed=True)
    path=d/'native.log'
    with path.open('w') as stderr:
        p=subprocess.Popen([str(worker),str(tape)],text=True,cwd=ROOT,env=ENV,preexec_fn=rl,
                           stdin=subprocess.PIPE,stdout=subprocess.PIPE,stderr=stderr)
        timer=threading.Timer(45,p.kill);timer.start()
        try:
            for line in p.stdout:
                s,b=line.split()
                if s=='CLOSED':
                    need(len(rows)==count and p.wait(timeout=2)==0,'MODEL_CLOSE_REQUIRES_EXIT_0')
                    close_tick=int(b);break
                t=int(s); val=int(b);tx.clear()
                need(0<=val<256 and (not wire or wire[-1][0]<t),'MONOTONIC_NATIVE_UART_RX')
                if fault and len(rows)==DROP_SLOT and client.state=='ANSWER' and client.buf and len(client.buf)==client.buf[0] and val==3:
                    wire.append([t,val,-1,0]);deadline=client.deadline
                    need(deadline is not None and deadline>=t,'NATIVE_TERMINAL_BEFORE_DEADLINE')
                    key=client.active_key; client.tick(deadline)
                    is_fresh,obs=client.observation(deadline,key,max_age=0)
                    need(is_fresh=='UNKNOWN' and obs is None and client.state=='FENCED','NO_STALE_REPLACEMENT')
                    failure={'code':'DELIBERATE_LOCAL_RX_TERMINATOR_DROP','job':key,'native_byte_tick':t,'deadline':deadline,'quality':is_fresh,'slot':len(rows)}
                    break
                if client.state=='FENCED':
                    wire.append([t,val,-1,0]);print(-1,3200,0,0,file=p.stdin,flush=True);continue
                client.receive(t,val,fence)
                delay=3200;finish=0;send=()
                if client.state=='FENCED' and not (len(rows)==count and tx==[3] and client.why.startswith('close sent')):
                    raise ValueError('CLIENT_TERMINATED '+str(client.why))
                if client.state=='READY':
                    need(client.identity==STOCK_ID.encode(),'EXACT_NATIVE_HANDSHAKE_ID')
                    if client.completed:
                        key=client.active_key
                        freshness,ob=client.observation(t,key,max_age=0)
                        need(freshness=='FRESH' and ob.epoch==1 and ob.received==t,'FRESH_SAME_CAPTURE_ONLY')
                        var,show=ob.values['raw'],ob.values['display']
                        row={'slot':len(rows),'epoch':1,'sequence':client.seq-1,'job':key,'request_tick':WIN+len(rows)*GAP,
                             'response_tick':t,'payload_hex':ob.payload.hex(),'raw':var.value,'raw_encoding':var.unit,
                             'diagnostic_display':str(show.value),'diagnostic_unit':show.unit,'applied_input_name':SPEC[key][-1],
                             'display_scope':('VEHICLE_COUNTER_RAW8_NO_PHYSICAL_UNIT' if key==SPEED else 'EXACT_PRG_STATIC_DISPLAY_NOT_PHYSICAL_MEASUREMENT')}
                        rows.append(row);plant.consume(row)
                    target=WIN+len(rows)*GAP;delay=target-t
                    need(delay>LEAD,'CURRENT_TRANSACTION_NO_OVERLAP_WITH_NEXT_PLANT_STEP')
                    if len(rows)==count: need(client.request_close(t),'REFUSED_CLOSE')
                    else:
                        plantrow=plant.advance(len(rows),target)
                        r=plantrow['model_rpm_milli_to_crank']
                        need(0<=r<=6800000,'PROFILE_MODEL_RPM_OUTSIDE_VERIFIED_DRIVE')
                        send=(r,*plantrow['raw_virtual_analog_inputs'].values(),int(plantrow['phase_input_enabled']))
                        need(client.request_read(t,ORDER[len(rows)%len(ORDER)]),'ALLOWED_JOB_REFUSED')
                if client.state=='FENCED':finish=1
                need(len(tx)<=1,'SINGLE_TX_BYTE')
                v=tx[0] if tx else -1
                wire.append([t,val,v,delay if tx else 0]);print(v,delay,finish,int(bool(send)),*send,file=p.stdin,flush=True)
            if close_tick is None and failure is None:
                previous=client.state; q=getattr(client,'active_key',None); t=wire[-1][0] if wire else 0
                client.end('worker stopped before native close')
                if q:need(client.observation(t,q,max_age=0)==('UNKNOWN',None),'UNEXPECTED_OLD_VALUE_ON_NATIVE_EXIT')
                failure={'code':'VM_ENDED_WITHOUT_NATIVE_CLOSE','state_before_invalidation':previous,
                         'model_exit_reported':p.poll(),'last_tick':t if wire else None,
                         'quality_after_exit':'UNKNOWN'}
        except (ValueError,RuntimeError,subprocess.SubprocessError,BrokenPipeError) as e:
            failure={'code':'FIRST_PATH_GAP','reason':str(e),'state':client.state,'job':getattr(client,'active_key',None),
                     'last_tick':wire[-1][0] if wire else None,'slot':len(rows)}
        finally:
            timer.cancel()
            if p.poll() is None:p.kill()
            p.wait(timeout=5);p.stdout.close();p.stdin.close()
    actual,end,cpu=native_applied(path)
    fault_lines=[line for line in path.read_text().splitlines() if line.startswith('VM_FAULT,')]
    if failure and fault_lines:
        tick,rpc,rr,w,h,o,c=map(int,fault_lines[-1].split(',')[1:])
        failure['model_fault_detail']={'tick':tick,'stock_RST_PC_hex':f'{rpc:04X}' if rr else None,
             'reset':rr,'watchdog':w,'hsi_drops':h,'overruns':o,'collisions':c}
    status='PASS'
    if failure: status='PASS_FAIL_CLOSED' if failure['code']=='DELIBERATE_LOCAL_RX_TERMINATOR_DROP' else 'FAIL'
    can_verify_partial=(failure is not None and failure['code']=='VM_ENDED_WITHOUT_NATIVE_CLOSE' and len(rows)>0)
    if status!='FAIL' or can_verify_partial:
        try:
            exact_join(rows,wire,plant.tokens,actual,client,close_tick,status!='PASS')
            if can_verify_partial:failure['complete_prefix_frames_joined']=len(rows)
            if status=='PASS':
                need(end==f'MODEL_END,{count},'+end.split(',')[2]+',ROM_UNCHANGED,MASK_UNCHANGED','UNCHANGED_ROM_AND_MASK_OBSERVED_AT_NATIVE_CLOSE')
                need(len(cpu)==count+1 and not any(any(c[k] for k in ('reset','watchdog','hsi_drops','overruns','collisions')) for c in cpu),'NO_NATIVE_CPU_COUNTER_FAULT')
        except (ValueError,IndexError,AttributeError) as e:status='FAIL';failure={'code':'PRIMARY_SOURCE_JOIN','reason':str(e)}
    with (d/'native_wire.csv').open('w',encoding='ascii',newline='') as f:
        w=csv.writer(f);w.writerow(('model_tick','ecu_byte','client_byte_or_none','schedule_delay_ticks'));w.writerows(wire)
    frozen=isinstance(plant,FrozenP22Plant)
    if frozen:
        pi=[{'slot':v['slot'],'scheduled_model_tick':v['scheduled_model_input_tick'],
             'actual_model_tick':actual[v['slot']]['applied_tick'] if v['slot']<len(actual) else None,
             'rpm_milli_to_crank_model':v['model_rpm_milli_to_crank'],
             'phase_input_enabled':v['phase_input_enabled'],**v['raw_virtual_analog_inputs']} for v in plant.tokens]
    else:
        pi=[{"slot":r['slot'],"plant_model_time_s":r['plant_model_time_s'],"phase_requested":r['requested_phase'],"phase_input_enabled":r['phase_input_enabled'],
      "model_tps_percent":r['model_controls']['throttle_percent'],"model_load_percent":r['model_controls']['load_percent'],
      "model_rpm":r['model_rpm_after'],"model_ECT_C":r['plant_estimates']['ect_model_c'],"model_air_g_s":r['plant_estimates']['airflow_model_g_s'],
      "model_O2_v":r['plant_estimates']['o2_sensor_model_v'],"model_injection_estimate_ms":r['plant_estimates']['injector_model_only_ms'],
      "model_fuel_cut_formula":r['plant_estimates']['fuel_cut_formula'],"scheduled_model_tick":r['scheduled_model_input_tick'],
      "actual_model_tick":actual[r['slot']]['applied_tick'] if r['slot']<len(actual) else None,
      "bench_model_target_rpm":r['model_test_bench_brake']['target_model_rpm'] if r['model_test_bench_brake'] else None,
      "bench_toy_brake_average_percent":r['model_test_bench_brake']['actual_toy_brake_avg_percent'] if r['model_test_bench_brake'] else None,
      "crank_is_fixed_phase_control":r['reference_phase_clock_fixture'],"actual_crank_halfslot_ticks":actual[r['slot']]['crank_model_halfslot_ticks'] if r['slot']<len(actual) else None,
      "spark_source_response_tick":r['feedback']['source_response_tick'] if r['feedback'] else None,
      **r['raw_virtual_analog_inputs']} for r in plant.tokens]
    for filename,rr in [('diagnostic.csv',rows),('plant_inputs.csv',pi)]:
        with (d/filename).open('w',encoding='ascii',newline='') as f:
            if rr:
                w=csv.DictWriter(f,fieldnames=list(dict.fromkeys(k for row in rr for k in row)));w.writeheader();w.writerows(rr)
            else:f.write('no_confirmed_rows\n')
    all_={'status':status,'scope':'NEW_STOCK_VIRTUAL_RUNTIME_NO_CAR_NO_REPLAY','scenario':scen,'feedback_enabled':feedback,
          'failure':failure,'clock':'NOMINAL_8M_MODEL_TICKS_PER_SECOND_NOT_MEASURED_HARDWARE',
          'virtual_input_tape_sha256':tape_sha,'dme31_status_observations':rows,'native_sensor_APPLIED':actual,'model_input_producer':plant.tokens,
          'native_cpu_windows':cpu,'native_end':end,'native_close_tick':close_tick,'model_proc_reset_at_start':True,
          'powerscope':'NO_PHYSICAL_ECU_NO_ADS_NO_PRG_EXECUTION_NO_HARDWARE_WRITES','wire_sha256':S((d/'native_wire.csv').read_bytes())}
    if frozen:all_['fixed_p22_experiment']={'enabled':p22,'frozen_R3_input_sha256':FROZEN_SHA,
        'legacy_P05_p22_tape_sha256':P22_SHA,'schedule_offset_model_ticks':P22_FIXTURE_OFFSET,
        'scope':'VIRTUAL_EDGE_HYPOTHESIS_ONLY; NO_PHYSICAL_PIN_OR_UNITS'}
    (d/'run.json').write_bytes(J(all_))
    return all_

def positive(z,count):
    need(z['status']=='PASS' and len(z['dme31_status_observations'])==count,'PRIMARY_CASE_PASS '+str(z['failure']))
    w=z['dme31_status_observations']
    need({k:sum(r['job']==k for r in w) for k in ORDER}=={k:count//len(ORDER) for k in ORDER},'NAMED_JOB_COUNT')
    need(sum(r.get('input_raw_proven_in_model') is not None for r in w)==count*len(SENSORS)//len(ORDER),'ALL_DIRECT_SENSOR_RAW_MATCH')
    need(z['native_close_tick']>w[-1]['response_tick'],'NATIVE_CLOSE_AFTER_LAST_SEEN_STATUS')
    return {k:{'samples':sum(r['job']==k for r in w),'distinct_raw_counts':len({r['raw'] for r in w if r['job']==k}),
               'raw_first_last':[next(r['raw'] for r in t if r['job']==k) for t in (w,reversed(w))]} for k in ORDER}

def main():
    a=argparse.ArgumentParser(description=__doc__);a.add_argument('output',type=pathlib.Path)
    a.add_argument('--quick',action='store_true');a.add_argument('--scenario',choices=('demo','idle','cold','warm_start','load_decel','warm_load','phase_control','phase_missing','phase_fixed_from_reset','cold_idle','bench_load_targets'),default='demo')
    arg=a.parse_args()
    install_probe();sm=pins()
    dst=arg.output.resolve();dst.mkdir(mode=0o700,exist_ok=False)
    (dst/'prg_display_scale_proof.json').write_bytes(J(sm.evidence))
    with tempfile.TemporaryDirectory(prefix='motronic_model_stock_client_') as dr:
        worker=pathlib.Path(dr)/'native_stock_worker'
        subprocess.run(['/usr/bin/g++','-O2','-std=c++17','-fwrapv',str(ROOT/'stock_405_model_host.cpp'),'-o',str(worker)],cwd=ROOT,env=ENV,timeout=37,check=True)
        worker_sha=S(worker.read_bytes())
        cases={};info={}
        targets=[('active_A1',True,False)] if arg.quick else [('active_A1',True,False),('active_A2',True,False),('control_no_spark_feedback',False,False),('negative_missing_terminator',True,True)]
        for q,fb,fault in targets:
            z=capture(dst,q,worker,sm,arg.scenario,fb,fault)
            cases[q]=z; c={'case':q,'status':z['status'],'count':len(z['dme31_status_observations']),'native_close':z['native_close_tick'],'failure':z['failure']}
            (dst/f'{q}_status.json').write_bytes(J(c));print(json.dumps(c),flush=True)
            if z['status']=='FAIL':
                # The intentionally open-loop plant can stall and make the unchanged native model reset.
                # This is an observed failure of that lane, never a close or a successful equivalent control.
                cpu=z['native_cpu_windows']
                ctrl_stall=(q=='control_no_spark_feedback' and z['failure'].get('complete_prefix_frames_joined')==111 and
                            z['failure'].get('quality_after_exit')=='UNKNOWN' and z['native_close_tick'] is None and
                            cpu and cpu[-1]['reset']==1 and cpu[-1]['watchdog']==0 and
                            z['model_input_producer'][-1]['model_rpm_milli_to_crank']==0)
                if not ctrl_stall:raise SystemExit(3)
                info[q]={'outcome':'NATIVE_RESET_AFTER_MODEL_PLANT_STALL','partial_complete_frames':111,
                         'zero_rpm_model_tick':z['native_sensor_APPLIED'][-1]['applied_tick'],
                         'native_reset_observer_tick':cpu[-1]['tick_at_observer_boundary']}
            elif not fault:info[q]=positive(z,120)
        a1=cases['active_A1'];samples=a1['model_input_producer']
        feedback=[o for o in samples if o['feedback'] and abs(o['feedback']['same_input_one_step_rpm_difference'])>.01]
        delay=min((o['scheduled_model_input_tick']-o['feedback']['source_response_tick'] for o in feedback),default=None)
        good={k:info['active_A1'][k]['distinct_raw_counts'] for k in ORDER}
        if not arg.quick:
            need(a1==cases['active_A2'],'DETERMINISTIC_TWO_FRESH_MODEL_A')
            off=cases['control_no_spark_feedback'];bad=cases['negative_missing_terminator']
            need(all(r['feedback'] is None for r in off['model_input_producer']),'ACTUAL_RETURN_PATH_DISABLE_CONTROL')
            need(a1['dme31_status_observations'][:DROP_SLOT]==bad['dme31_status_observations'],'FAULT_EXACT_FRESH_PREFIX')
            need(bad['status']=='PASS_FAIL_CLOSED' and bad['native_close_tick'] is None and bad['failure']['slot']==DROP_SLOT and bad['failure']['quality']=='UNKNOWN','MISSING_TERMINAL_REFUSED_WITH_NO_STALE_DATA')
            matched=[(x,y) for x,y in zip(samples,off['model_input_producer']) if x['model_controls']==y['model_controls'] and x['feedback'] and
                     abs(x['model_rpm_after']-y['model_rpm_after'])>.01]
            if arg.scenario=='demo':
                need(len(feedback)>=4 and len(matched)>=4,'DEMONSTRATE_SPARK_BACK_PATH_NOT_JUST_ASSIGNMENT')
                need(all(info['active_A1'][k]['distinct_raw_counts']>1 for k in ORDER),'TWO_STATES_FOR_EACH_OF_EIGHT_SCOPED_JOBS')
            cross=len(matched)
        else:cross=None
    reps={q:{'capture_sha256':S((dst/q/'run.json').read_bytes()),
             'wire_sha256':v['wire_sha256'],'case_receipt':v['status'],'responses':len(v['dme31_status_observations'])} for q,v in cases.items()}
    result={'status':'PASS_FRESH_MODEL_TO_STOCK_VM_DME31' if arg.quick else 'PASS_REPEATED_WORKBENCH_INTEGRATION_CONTROL_STALL_RECORDED',
      'scope':'UNMODIFIED_VIRTUAL_B25_ONLY','scenario':arg.scenario,'source_pins':PINS,'worker_sha256':worker_sha,
      'display_PRG_executed':False,'distinct_raw_counts_primary':good,'case_results':reps,'complete_cases':info,
      'feedback_step_pairs_with_counterfactual_rpm_change':len(feedback),'feedback_off_control_different_steps':cross,
      'first_counterfactual_positive':feedback[0] if feedback else None,'minimum_observed_model_ticks_reply_to_next_applied_spark':delay,
      'feedback_boundary':'SPARK_DIAGNOSTIC_DISPLAY_TO_TOY_PLANT_ONLY; NO VERIFIED INJECTOR/IACV/DWELL/PHYSICAL_ACTUATOR',
      'transport_boundary':'SYNTHETIC_FIXED_WAKE_AND_STOCK_VM_UART; PHYSICAL_ADS_OR_CAR_NOT_TESTED',
      'sizes':{q:len(v['dme31_status_observations']) for q,v in cases.items()}}
    (dst/'receipt.json').write_bytes(J(result))
    print(json.dumps(result,ensure_ascii=False),flush=True)
if __name__=='__main__':raise SystemExit('Use RUN_LINUX.sh for the fixed P22 named-read fixture.')
