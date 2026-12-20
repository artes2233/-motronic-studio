import csv,hashlib,json,os,subprocess,sys,tempfile,threading
from pathlib import Path
from normal_profile import NormalDME31,META
ROOT=Path(__file__).resolve().parent
pins={'normal_dme31.json':'fdfaf316ae5ef8a31e0e59ce77fb63403aed41e9385a45f83698edb91124cf60','base.csv':'86f955220e8755488cc237c6e5392763c8af954d198df59e19954870ff4fa93a','7951.bin':'57302f5be00760fae50a1a4e033a19ba7206b0709201f44d5e21f086f4536822','mask.bin':'5923ed1baf97bf52dcd9b01f62e9414239412af846ad310ae63c539a473e61b8'}
keys={'speed_display':'STATUS_MOTORDREHZAHL','ect_selector8':'STATUS_MOTORTEMPERATUR'}

def rom_diff_info(rom_bytes):
    stock=(ROOT/'7951.bin').read_bytes()
    if len(rom_bytes)!=32768:raise ValueError('ROM must be exactly 32768 bytes')
    diffs=[i for i,(a,b) in enumerate(zip(stock,rom_bytes)) if a!=b]
    return dict(
        sha256=hashlib.sha256(rom_bytes).hexdigest(),
        is_stock=(len(diffs)==0),
        diff_count=len(diffs),
        first_diffs=[dict(offset=f'0x{i:04X}',stock=f'{stock[i]:02X}',patch=f'{rom_bytes[i]:02X}') for i in diffs[:64]],
        sum16=sum(rom_bytes)&0xffff,
    )

def scenario(path,factor,channel,value,adc0=None,adc2=None,adc3=None):
    if not .8<=factor<=1.4 or channel not in range(8) or value not in range(1024):raise ValueError('input range')
    for a in (adc0,adc2,adc3):
        if a is not None and (type(a)!=int or a not in range(1024)):raise ValueError('ADC range')
    events=[]
    for line in (ROOT/'base.csv').read_text().splitlines():
        t,k,i,v=line.split(';')
        if k not in ('HSI','P23','ADC','BOARD'):raise ValueError(k)
        t=int(t)*1.5
        a=21000000; span=3000000
        u=max(0,min(t-a,span))
        back=max(0,min(t-27000000,span))
        t+= (1/factor-1)*(u*u/(2*span)+max(0,t-a-span)-back*back/(2*span)-max(0,t-27000000-span))
        events.append((round(t),k,i,v))
    events.append((21000000,'MUX',channel,value))
    events.append((26200000,'MUX',channel,840+12*channel))
    if adc0 is not None:events.append((21000000,'ADC',0,adc0))
    if adc2 is not None:events.append((21000000,'ADC',2,adc2))
    if adc3 is not None:events.append((21000000,'ADC',3,adc3))
    path.write_text(''.join(f'{t};{k};{i};{v}\n' for t,k,i,v in sorted(events,key=lambda e:e[0])))

def run(factor=1.25,channel=1,value=300,long=False,rom_path=None,adc0=None,adc2=None,adc3=None):
    jobs=keys.copy()
    if long:
        from drive import generate,START
        jobs.update(hlm_adc0='STATUS_LMM_VOLT',tps_adc2='STATUS_DKP_VOLT',ubatt_adc3='STATUS_UBATT',ignition_ae='STATUS_ZUENDWINKEL')
    total=120 if long else 12
    for f,h in pins.items():
        if hashlib.sha256((ROOT/f).read_bytes()).hexdigest()!=h:raise ValueError(f)
    active_rom=Path(rom_path) if rom_path else (ROOT/'7951.bin')
    rom_bytes=active_rom.read_bytes()
    if len(rom_bytes)!=32768:raise ValueError('ROM must be exactly 32768 bytes')
    rows=[];wire=[];tx=[]
    client=NormalDME31(tx.append,first_timeout=19000000,inter_timeout=600000,profile='bosch_405_verified_family')
    fence=object()
    client.begin_observed_wake(0,fence,idle_confirmed=True)
    with tempfile.TemporaryDirectory() as tmp:
        path=Path(tmp)/'input.csv'
        if long:generate(path)
        else:scenario(path,factor,channel,value,adc0=adc0,adc2=adc2,adc3=adc3)
        hso_path=Path(tmp)/'hso.json'
        env=os.environ.copy();env['VECU_HSO_LOG']=str(hso_path)
        cmd=[ROOT/('ecu.exe' if os.name=='nt' else 'ecu'),path,active_rom,ROOT/'mask.bin']
        proc=subprocess.Popen(cmd,cwd=ROOT,env=env,text=True,stdin=subprocess.PIPE,stdout=subprocess.PIPE)
        timer=threading.Timer(60,proc.kill);timer.start()
        try:
            for line in proc.stdout:
                t,b=line.split()
                if t=='CLOSED':
                    if len(rows)!=total or proc.wait()!=0:raise RuntimeError('incomplete')
                    run.last_hso_hw=json.loads(hso_path.read_text()) if hso_path.exists() else None
                    return rows,wire,int(b)
                t=int(t);b=int(b);tx.clear()
                if client.state=="FENCED":
                    wire.append([t,b,-1,0]);print(-1,3200,0,file=proc.stdin,flush=True);continue
                client.receive(t,b,fence)
                if client.state=='FENCED' and not (len(rows)==total and tx==[3] and client.why.startswith('close sent')):raise RuntimeError((t,len(rows),client.why))
                delay=3200;finish=0
                if client.state=='READY':
                    if client.completed:
                        key=client.active_key
                        state,o=client.observation(t,key,max_age=0)
                        if state!='FRESH':raise RuntimeError(state)
                        raw,display=('rCD','rpm_display') if key=='speed_display' else ('raw','display')
                        if key=='hlm_adc0':raw,display='adc0','hlm_display'
                        d=o.values[display]
                        rows.append(['VM_ONLY',t,client.seq-1,jobs[key],o.payload.hex(),o.values[raw].value,str(d.value) if key not in keys else d.value,d.unit])
                    delay=START+len(rows)*2000000-t if long else 80000
                    if delay<3200:raise RuntimeError("missed request deadline")
                    if len(rows)==total:client.request_close(t)
                    elif not client.request_read(t,list(jobs)[len(rows)%len(jobs)]):raise RuntimeError('read refused')
                if client.state=='FENCED':finish=1
                v=tx[0] if tx else -1
                wire.append([t,b,v,delay if tx else 0])
                print(v,delay,finish,file=proc.stdin,flush=True)
            raise RuntimeError('VM stopped before close')
        finally:
            timer.cancel()
            if proc.poll() is None:proc.kill()
            proc.wait();proc.stdout.close();proc.stdin.close()

if __name__=='__main__':
    args=sys.argv[1:]
    rom_arg=args[3] if len(args)>=4 else None
    rows,wire,end=run(*[f(x) for f,x in zip((float,int,int),args[:3])],rom_path=rom_arg)
    print(*rows,end,sep='\n')
