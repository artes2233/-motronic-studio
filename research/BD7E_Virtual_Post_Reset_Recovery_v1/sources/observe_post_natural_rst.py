from __future__ import annotations
import csv,hashlib,json,pathlib,subprocess,sys,threading,time,uuid
from engine_dme31_bridge import ScopedDME31,install_probe,pins,rl,ENV,STOCK_ID,SENSORS,SOURCE_KEYS
from engine_physics import M50B25Physics

ROOT=pathlib.Path(__file__).resolve().parent
UNCHANGED=281_000_000
HZ=8_000_000
PER=320_000
GAP=1_630_000
JOBS=('STATUS_MOTORDREHZAHL','STATUS_MOTORTEMPERATUR','STATUS_AN_LUFTTEMPERATUR','STATUS_LMM_VOLT','STATUS_DKP_VOLT','STATUS_UBATT','STATUS_ZUENDWINKEL','STATUS_L_SONDE')
FAST=tuple(JOBS[i] for i in (0,4,0,4,3,6,0,4,0,4,7,3,1,2,5,6))
FENCED='FENCED'
def need(ok,what):
    if not ok:raise ValueError(what)
def writecsv(file,fields,rows):
    with file.open('x',encoding='ascii',newline='') as f:
        w=csv.DictWriter(f,fieldnames=fields);w.writeheader();w.writerows(rows)
def run(mode):
    case='stopped_first'
    need(mode in ('second_wake','hold_idle'),'FIXED_TEST_MODE')
    install_probe()
    scale=pins()
    d=ROOT/('probe_'+mode);d.mkdir()
    tx=[]
    client=ScopedDME31(tx.append,scale)
    plant=M50B25Physics(20.0)
    plant.s.rpm=0
    plant.s.ect_c=82.0 if case=='running_first' else 68.0
    ids=[];diag=[];native=[];ctrl=[];links=[];closed=[];ray=[]
    keys=('model_tick','retired_cumulative','hsi_edges_cumulative','guest_resets','watchdog_resets')
    clr=None;proven_fresh=None;first_at=None;spark=None;target=0;local=0;epoch=0;request=None
    power=None;off=None;tick0=-1;clock0=0
    start_at=4.0 if case=='stopped_first' else .36
    end_start=start_at+1.46
    eol=22.0 if case=='stopped_first' else 15.0
    requested=False;want_close=False;yes_wave=False
    token=object()
    test_input='running_first' if case=='running_first' else 'stopped_first'
    start_ns=time.monotonic_ns()
    runid=uuid.uuid4().hex
    error=None;reset=None;native_close_after_rst=False;fence_samples=[];old_fence=None;negative_old_delivery=None
    with (d/'native_replies.log').open('x',encoding='ascii') as stderr:
        p=subprocess.Popen([str(ROOT/'observer_post_natural_rst'),str(ROOT/'zero_boot.csv')],text=True,cwd=ROOT,env=ENV,preexec_fn=rl,stdin=subprocess.PIPE,stdout=subprocess.PIPE,stderr=stderr)
        timeout=threading.Timer(45,p.kill);timeout.start()
        try:
            for line in p.stdout:
                q=line.split()
                msg=q[0]
                ray.append(line.rstrip())
                fields=[int(i) for i in q[1:]]
                if msg=='POWERED':
                    need(power is None and len(fields)==5 and all(x==0 for x in fields),'POWERED_IDENTITY')
                    power=dict(zip(keys,fields));continue
                if msg=='POWER_OFF':
                    need(power is not None and reset is not None and not yes_wave and len(fields)==5 and
                         fields[0]>=tick0 and fields[2]==reset['crank_edges'] and fields[3:]==[1,0],'INVALID_POWER_OFF')
                    off=dict(zip(keys,fields))
                    need(p.wait(timeout=2)==0,'NO_SUCCESSFUL_POWER_OFF')
                    break
                if msg=='NATIVE_RST_FENCE':
                    need(reset is None and yes_wave and epoch==1 and len(fields)==10 and fields[0]==1 and
                         fields[1]==118339190 and fields[3:7]==[14815,0xbd7e,0x2080,1],'WRONG_NATIVE_RESET')
                    need(len(diag)==57 and request is not None and request['epoch']==1,'EXPECTED_PENDING_OLD_REQUEST')
                    old_fence=token
                    reset=dict(zip(('epoch','model_tick','retired','crank_edges','reset_pc','native_next_pc','guest_resets',
                                    'queued_host_frames_discarded','partial_frame_samples','unpublished_native_frame'),fields))
                    reset['discarded_unconfirmed_request']=request
                    client.tick(fields[1]);client.end('actual native guest reset: old transfer invalid')
                    tx.clear()
                    # Host-only observation: a genuine byte from the old recording stays fenced.
                    # This is not sent to the guest or native wire.
                    client.receive(fields[1],native[-1]['byte'],old_fence)
                    need(tx==[] and not client.values and client.identity is None and
                         client.observation(fields[1],JOBS[0],max_age=0)==('UNKNOWN',None),'OLD_ROUTE_NOT_FENCED')
                    negative_old_delivery=dict(scope='HOST_CLIENT_ONLY',actual_old_wire_row=len(native)+1,
                                               value_after='UNKNOWN',native_rx_injected=False)
                    yes_wave=False;request=None;spark=None;proven_fresh=None
                    continue
                if msg=='WAKE':
                    need(len(fields)==4 and yes_wave and fields[0]==epoch+1 and fields[3]>=fields[1] and fields[2]>fields[1],'MODEL_WAKE_ORDER')
                    epoch,clock0,wake_at,applied=fields
                    token=object()
                    if epoch==2:need(reset and token is not old_fence and clock0==144000000 and
                                     ctrl[-1]['model_RPM']==0 and ctrl[-1]['HSI_delivered']==reset['crank_edges'],'NEW_WAKE_SCOPE')
                    arm=applied if epoch==2 else clock0
                    client.begin_observed_wake(arm,token,idle_confirmed=True)
                    need(client.observation(arm,JOBS[0],max_age=0)==('UNKNOWN',None),'TOO_EARLY_DIAGNOSTIC_VALUE')
                    links.append(dict(epoch=epoch,wake_anchor=clock0,first_drive=wake_at,native_apply_tick=applied));local=0;request=None;proven_fresh=None;first_at=None;spark=None
                    continue
                if msg=='EPOCH_CLOSE':
                    need(len(fields)==6 and yes_wave and fields[0]==epoch==2 and fields[-2:]==[1,0] and
                         fields[3]==reset['crank_edges'] and client.state==FENCED,'INVALID_NATIVE_CLOSE')
                    native_close_after_rst=True
                    closed.append(dict(epoch=epoch,**dict(zip(keys,fields[1:]))));yes_wave=False;spark=None
                    continue
                if msg=='PLANT':
                    i,t,actual,edges,ret=fields
                    need(i==len(ctrl) and t==i*PER and t<=actual<t+200 and actual>tick0,'PUMP_STOCK_CLOCK')
                    tick0=actual
                    sec=t/HZ
                    stale_angle=(spark is None or epoch!=spark[2] or actual-spark[1]>16_000_000)
                    throttle=(0 if sec<7.3 or sec>=12.6 else 8) if case=='stopped_first' else (0 if sec<8.1 or sec>=12.2 else 14)
                    applied_load=11.0 if sec<10.0 else 13.0
                    air=25.0 if sec>=9.5 else 20.0
                    crank_drive=bool(start_at<=sec<end_start)
                    engine_enable=(sec<13.5 if case=='stopped_first' else True)
                    plant.set_controls(tps_pct=throttle,load_pct=applied_load,ambient_c=air,ignition_on=engine_enable,starter_on=crank_drive)
                    if i:
                        plant.step(.01,modeled_spark_override=None if stale_angle else spark[0])
                        plant.step(.01,modeled_spark_override=None if stale_angle else spark[0])
                        plant.step(.01,modeled_spark_override=None if stale_angle else spark[0])
                        plant.step(.01,modeled_spark_override=None if stale_angle else spark[0])
                    raw=plant.to_vm_raw();rpm=round(1000*plant.s.rpm)
                    command=0
                    if not requested:
                        need(not diag,'STALE_PRECONTACT_ROW')
                        reason=(sec>=.64 if case=='stopped_first' else sec>=3.0 and 400000<=rpm<1800000)
                        if reason:command=1;requested=True;yes_wave=True
                    if reset is not None:
                        need(actual>reset['model_tick'] and ret>reset['retired'] and edges==reset['crank_edges'] and
                             rpm<40000 and not engine_enable and not crank_drive,'POST_RESET_ENGINE_OR_CPU_SCOPE')
                        if not yes_wave and not native_close_after_rst:
                            need(client.observation(actual,JOBS[0],max_age=0)==('UNKNOWN',None),'STALE_DURING_FENCE')
                            fence_samples.append((actual,ret,edges,rpm))
                            if mode=='second_wake' and t==144000000:
                                need(rpm==0 and epoch==1,'NOT_TRUE_MODEL_ZERO');command=1;yes_wave=True
                    if sec>=eol:want_close=True
                    if want_close and not yes_wave:command=2
                    ctrl.append(dict(run_id=runid,slot=i,target_tick=t,native_applied_tick=actual,retired=ret,HSI_delivered=edges,model_powered=True,
                       model_combustion_enabled=engine_enable,starter=crank_drive,model_pedal_pct=throttle,model_load_pct=applied_load,model_RPM=round(plant.s.rpm,5),
                       model_IAT_C=air,native_action=command,**{name:raw[k] for name,k in zip(SENSORS,SOURCE_KEYS)}))
                    print(command,rpm,1,*(raw[k] for k in SOURCE_KEYS),file=p.stdin,flush=True)
                    continue
                need(msg=='RX' and len(fields)==2 and yes_wave,'RX_WITHOUT_SESSION')
                t,b=fields
                event_host=time.monotonic_ns()-start_ns
                need(0<=b<=255 and t<UNCHANGED and (not native or native[-1]['tick']<t),'RX_INVALID')
                tx.clear()
                client.receive(t,b,token)
                delay=3200;finish=0
                if client.state==FENCED:
                    need(client.why.startswith('close sent') and len(tx)==1,'REJECT:'+str(client.why))
                    finish=1
                if client.state=='READY':
                    need(client.identity==STOCK_ID.encode(),'NATIVE_ID_MISMATCH')
                    if client.completed==0:
                        need(first_at is None,'DUPLICATE_ID')
                        first_at=t; ids.append(dict(run_id=runid,epoch=epoch,identity=client.identity.decode(),model_tick=t,source='ACTUAL_VIRTUAL_DME31_FRAME',engine_model_rpm=ctrl[-1]['model_RPM'],crank_edges=ctrl[-1]['HSI_delivered']))
                    else:
                        need(request is not None and client.completed==local+1 and request['epoch']==epoch,'UNEXPECTED_RESPONSE')
                        key=request['job']
                        yes,o=client.observation(t,key,max_age=0)
                        need(yes=='FRESH' and o is not None and o.epoch==epoch and o.received==t and client.seq-1==request['sequence'] and t>request['request_tick'],'WRONG_NAMED_RESPONSE')
                        diag.append(dict(**request,response_tick=t,payload_hex=o.payload.hex(),raw=o.values['raw'].value,
                          diagnostic_display=str(o.values['display'].value),diagnostic_unit=o.values['display'].unit,host_ns=event_host,live_worker=p.poll() is None,
                          native_response_line=len(native)+2))
                        if key==JOBS[6]:
                            angle=float(o.values['display'].value);spark=(angle,t,epoch) if 4<=angle<=45 else None
                        local+=1;request=None
                    target=clock0+20_000_000+GAP*local
                    check=tick0<HZ*20
                    if want_close or local>=127 or epoch==2 and local==1:
                        need(client.request_close(t),'NORMAL_CLOSE_NOT_READY')
                    else:
                        job=JOBS[0] if epoch==2 else FAST[len(diag)%len(FAST)]
                        request=dict(run_id=runid,epoch=epoch,slot=len(diag),sequence=client.seq+1,job=job,request_tick=target)
                        need(client.request_read(t,job),'DENIED_NAMED_JOB')
                    delay=target-t
                    need(LEAD_ON_CLIENT<delay<=2_000_000,'TARGET_TIME_GAP '+str(delay))
                need(len(tx)<=1,'MULTIPLE_UART_WRITES')
                val=tx[0] if tx else -1
                native.append(dict(run_id=runid,epoch=epoch,tick=t,byte=b,next_byte=val,next_delay=delay if tx else 0))
                print(val,delay,finish,file=p.stdin,flush=True)
            if off is None: raise ValueError('UNCONFIRMED_POWER_OFF rc='+str(p.poll()))
            need(reset and fence_samples and negative_old_delivery,'MISSING_RESET_FENCE')
            post=[x for x in diag if x['epoch']==2]
            if mode=='second_wake':
                need(len(ids)==2 and len(post)==1 and len(closed)==1 and native_close_after_rst and
                     post[0]['job']==JOBS[0] and post[0]['raw']==0 and post[0]['response_tick']>ids[1]['model_tick'] and
                     ids[1]['engine_model_rpm']==0 and ids[1]['crank_edges']==reset['crank_edges'],'SECOND_FRESH_ZERO_NOT_PROVEN')
            else:
                need(len(ids)==1 and not post and not closed and not any(q['epoch']!=1 for q in native),
                     'NO_WAKE_MUST_STAY_UNCONFIRMED')
        except (ValueError,RuntimeError,BrokenPipeError,subprocess.SubprocessError) as x:
            error=str(x)
        finally:
            timeout.cancel()
            if p.poll() is None:p.kill()
            p.wait(timeout=3);p.stdin.close();p.stdout.close()
    fkey=('run_id','epoch','slot','sequence','job','request_tick','response_tick','payload_hex','raw','diagnostic_display','diagnostic_unit','host_ns','live_worker','native_response_line')
    writecsv(d/'ecu.csv',fkey,diag)
    writecsv(d/'wire.csv',('run_id','epoch','tick','byte','next_byte','next_delay'),native)
    if ctrl:writecsv(d/'model.csv',tuple(ctrl[0]),ctrl)
    (d/'native_stdout.txt').write_text('\n'.join(ray)+'\n')
    rh=[(i['response_tick'],i['raw'],i['diagnostic_display']) for i in diag if i['job']==JOBS[0]]
    tracked=[r for r in ctrl if r['slot']%25==0]
    short=[{k:r[k] for k in ('target_tick','starter','model_pedal_pct','model_RPM','HSI_delivered','retired')} for r in tracked]
    ext=dict(rom_sha=hashlib.sha256((ROOT/'7951.bin').read_bytes()).hexdigest(),mask_sha=hashlib.sha256((ROOT/'mask.bin').read_bytes()).hexdigest(),
      case=mode,run_id=runid,scope='EXACT_STOCK_VIRTUAL_POST_RST_OBSERVER_ONLY',fault=error,power_on=power,identity_receipts=ids,native_close=closed,power_off=off,
      native_guest_reset=reset,fenced_sample_count=len(fence_samples),first_fenced_sample=fence_samples[0] if fence_samples else None,
      last_fenced_sample=fence_samples[-1] if fence_samples else None,host_stale_test=negative_old_delivery,
      worker_pid=p.pid,native_model_wakes=links,guard_unchanged=True,old_session_closed=False,
      movement=short,rpm_actual=rh,rows=len(diag),worker_returncode=p.returncode)
    (d/'receipt.json').write_text(json.dumps(ext,indent=2)+'\n')
    print(json.dumps(ext,separators=(',',':')))
    return 0 if error is None else 1
LEAD_ON_CLIENT=320_000
if __name__=='__main__':
    assert len(sys.argv)==2 and sys.argv[1] in ('second_wake','hold_idle')
    raise SystemExit(run(sys.argv[1]))

