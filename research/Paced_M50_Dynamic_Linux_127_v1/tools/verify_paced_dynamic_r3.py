"""One bounded physical-inert R3 process. Live engine, model pedal and intake."""
import csv,hashlib,json,pathlib,queue,subprocess,sys,threading,time,uuid
base=pathlib.Path(sys.argv[1]).resolve(); work=pathlib.Path(sys.argv[2]).resolve();mode=sys.argv[3]
assert mode in ('control','driven')
work.mkdir(exist_ok=False)
sys.path.insert(0,str(base/'src'))
import engine_dme31_bridge as r3
r3.install_probe(); scales=r3.pins()
src=(r3.ROOT/'stock_405_model_host.cpp').read_bytes()
assert r3.S(src)=='e207798d99fc1e13588d67573ec08ef3b211e23665013b5ba96fb96c45b8520d'
edits=((b'c.cycles<265000000',b'c.cycles<281000000'),(b'plant_count>=120',b'plant_count>=127'))
patched=src
for a,b in edits:
    assert patched.count(a)==1
    patched=patched.replace(a,b)
cpp=work/'stock_405_model_host_bounded127.cpp';cpp.write_bytes(patched)
exe=work/'stock_405_model_host_bounded127'
subprocess.run(['/usr/bin/g++','-I',str(r3.ROOT),'-O2','-std=c++17','-fwrapv',str(cpp),'-o',str(exe)],cwd=r3.ROOT,env=r3.ENV,timeout=37,check=True)
moves=((6.25,'pedal',26),(15.25,'pedal',0),(21.25,'intake',32),(26.25,'intake',20))
run_id=uuid.uuid4().hex;ctrl_events=queue.Queue(maxsize=8)
paced=(mode=='driven')
t0=None;pacing=.265;stop=threading.Event()
class DynamicPlant(r3.Plant):
    controls={'pedal':0,'intake':20}
    accepted=[]
    def __init__(self,fb,scen):
        super().__init__(fb,scen);self.controls=self.controls.copy()
    def phase(self,i):
        return 'MANUAL_WARM_FIXED_MODEL_LOAD',self.controls['pedal'],11,self.controls['intake'],False
    def advance(self,i,t):
        global t0
        if t0 is None:
            t0=time.monotonic()
            if paced:
                def operator():
                    for offset,k,v in moves:
                        if stop.wait(max(0,t0+offset-time.monotonic())):break
                        ctrl_events.put_nowait((k,v,round((time.monotonic()-t0)*1e9)))
                threading.Thread(target=operator,daemon=True).start()
        if paced and stop.wait(max(0,t0+pacing*i-time.monotonic())):
            raise RuntimeError('LOCAL_STOP')
        while not ctrl_events.empty():
            k,v,host=ctrl_events.get_nowait()
            assert k in self.controls and type(v) is int and (0<=v<=100 if k=='pedal' else 0<=v<=50)
            self.controls[k]=v
            self.accepted.append({'run_id':run_id,'channel':k,'value':v,'request_host_elapsed_ns':host,'assigned_slot':i,'scheduled_apply_tick':t-r3.LEAD})
        return super().advance(i,t)
r3.Plant=DynamicPlant
before=time.monotonic()
try:
    d=r3.capture(work,'run',exe,scales,'bench_load_targets',count=127)
finally:
    stop.set()
wall=time.monotonic()-before
p=d['dme31_status_observations']; a=d['native_sensor_APPLIED']
print(mode,'wall',round(wall,3),'status',d['status'],'rows',len(p),'native close',d['native_close_tick'],d['failure'],flush=True)
if d['status']!='PASS':
    raise SystemExit(2)
assert len(p)==len(a)==127 and d['native_close_tick']>p[-1]['response_tick']
assert d['native_end'].endswith('ROM_UNCHANGED,MASK_UNCHANGED')
assert all(not c['reset'] and not c['watchdog'] for c in d['native_cpu_windows'])
assert [r['sequence'] for r in p]==list(range(3,256,2))
assert [x['slot'] for x in a]==list(range(127))
assert all(x['applied_tick']<y['request_tick']<y['response_tick'] for x,y in zip(a,p))
assert (len(DynamicPlant.accepted)==4 and 31<wall<44) if paced else not DynamicPlant.accepted
anchors=[]
for job,key,phase in [('STATUS_DKP_VOLT','ADC2','pedal'),('STATUS_AN_LUFTTEMPERATUR','MUX0','intake')]:
    for val in ([0,26,0] if phase=='pedal' else [20,32,20]):
        anchors.append((job,val))
samples=[]
base_values={'pedal':0,'intake':20}
for n,ev in enumerate(DynamicPlant.accepted):
    kind=ev['channel']; case='STATUS_DKP_VOLT' if kind=='pedal' else 'STATUS_AN_LUFTTEMPERATUR';raw_key='ADC2' if kind=='pedal' else 'MUX0'
    i=ev['assigned_slot']
    beginning=next((x for x in reversed(p[:i]) if x['job']==case),None)
    follow=next(x for x in p[i:] if x['job']==case)
    first=a[i]; second=a[follow['slot']]
    assert beginning is not None and first['applied_tick']<=second['applied_tick']<follow['request_tick']<follow['response_tick']
    assert follow['raw']==second['values'][raw_key]==first['values'][raw_key]
    samples.append({**ev,'applied_slot':i,'applied_tick':first['applied_tick'],'applied_raw':first['values'][raw_key],
        'first_job':case,'response_slot':follow['slot'],'response_tick':follow['response_tick'],'diagnostic_display':follow['diagnostic_display'],
        'diagnostic_unit':follow['diagnostic_unit'],'diagnostic_raw':follow['raw'],'previous_raw':beginning['raw']})
def median(xs):
    a=sorted(xs);return a[len(xs)//2]
rpm_before=rpm_hold=rpm_return=None
rpm=[r for r in p if r['job']=='STATUS_MOTORDREHZAHL']
if paced:
    start,release,_,_=DynamicPlant.accepted
    lo=start['assigned_slot'];hi=release['assigned_slot']
    rpm_before=median([int(float(r['diagnostic_display'])) for r in rpm if r['slot']<lo])
    rpm_hold=median([int(float(r['diagnostic_display'])) for r in rpm if lo+12<r['slot']<hi])
    rpm_return=median([int(float(r['diagnostic_display'])) for r in rpm if hi+22<r['slot']])
    assert rpm_hold>rpm_before+300 and rpm_hold>rpm_return+300
summary={'run_id':run_id,'scope':'FRESH_LINUX_FIRMWARE; LIVE_APPROXIMATE_M50_ENGINE_MODEL; SAME_PROCESS_NO_RESET','case':mode,
            'host_wall_s':round(wall,6),'model_duration_to_native_close_s':d['native_close_tick']/8000000,
            'response_count':127,'slot_pacing_wall_s':pacing if paced else None,'last_status_seq':255,'native_close_tick':d['native_close_tick'],
            'firmware_sha256':r3.ROM,'mask_sha256':r3.MASK,'host_source_sha256':r3.S(patched),'stock_model_base_sha256':r3.S(src),
            'rpm_before':rpm_before,'rpm_during_pedal':rpm_hold,'rpm_after_release':rpm_return,
            'controls':samples,'no_cpu_or_wd_reset':True,'same_native_process':True,'physical':False,'real_dme31_threshold_known':False}
work.joinpath('summary.json').write_bytes(r3.J(summary))
if samples:
    with (work/'pedal_intake_markers.csv').open('w',newline='') as f:
        w=csv.DictWriter(f,fieldnames=list(samples[0]));w.writeheader();w.writerows(samples)
print(json.dumps(summary,ensure_ascii=False),flush=True)
