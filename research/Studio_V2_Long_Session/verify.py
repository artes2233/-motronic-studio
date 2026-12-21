#!/usr/bin/env python3
"""Studio V2 sidecar acceptance gate. Raw native/app receipts, no VM writes.
Input manifest pins and file digests must come from the trusted test executor.
A pass is evidence-schema acceptance, not authentication by itself."""
import argparse,copy,hashlib,json,re,sys
from pathlib import Path
FW='57302f5be00760fae50a1a4e033a19ba7206b0709201f44d5e21f086f4536822'
PROFILE='B25_VM_STOCK_12MHZ_CLOCK_COMPAT'
PROFILE_HZ={PROFILE:12_000_000}
HOST_COMMIT='5b64861731371336019549c64278d38b215bc4d8'
TPS_MAP='7aaf371f10d8f0d3295633daaafdb677640eb9f8:2b30c7056080d7be3fc70454ca3872cfeb7a0126'

def exact_tps_map(pedal):
    # Equivalent to ModelThrottle.Voltage then ApproxM50.Volts for integer pedal.
    return round(100+860*pedal/100)
HEX=re.compile(r'^[0-9a-f]{64}$')
NATIVE='LOCAL_STUDIO_V2_NATIVE_ENTRYPOINT'

def require(q,msg):
    if not q: raise ValueError(msg)

def verify(p,worker,allow_fixture=False,rom=None):
    m,native,ui=p['manifest'],p['native'],p['ui']
    require(m['scope']==NATIVE or allow_fixture and m['scope']=='FIXTURE_ONLY','not captured at real Studio V2 entry point')
    require(HEX.fullmatch(worker) and m['workerSha']==worker and m['romSha']==FW and m['profile'] in PROFILE_HZ and m['nativeHz']==PROFILE_HZ[m['profile']],'unqualified profile/pin/clock')
    if m['scope']==NATIVE:
        require(rom is not None and len(rom)==32768 and hashlib.sha256(rom).hexdigest()==FW,'exact stock ROM bytes needed to validate H')
    require(m.get('hostCommit')==HOST_COMMIT and m.get('tpsMap')==TPS_MAP,'unsupported host TPS mapping')
    run,epoch=m['run'],m['epoch']
    require(isinstance(run,str) and len(run)>=16 and type(epoch) is int and epoch>0,'missing run and epoch')
    require(len(native)>1501 and len(native)<=50000,'needs >60 s at 40 ms per slot')
    def ident(r):return r['run']==run and r['epoch']==epoch
    def integer(v):return type(v) is int
    prev=None
    for i,w in enumerate(native):
        t0,t1=w['start'],w['end']
        require(ident(w) and w['source']=='NATIVE_WORKER' and w['slot']==i and integer(t0) and integer(t1) and (prev is None or t0==prev),'foreign/cached/skipped frame')
        require((i or t0==0) and abs(t1-(i+1)*(m['nativeHz']//25))<=32 and t1>t0,'invalid clock continuity')
        require(w.get('fault') is False,'worker fault')
        prev=t1
    target=p['map']
    require(target=={'id':1,'start':0xef0d,'end':0xef1c},'bad map pin: gate scoped to stock #1 EEFC only')
    stages=[]; idx=-1
    for r in ui['aba']:
        q=r['slot'];require(ident(r) and integer(q) and idx<q<len(native),'A/B/A run or slot order')
        f=native[q]; newer=f['start']>60*m['nativeHz']
        require(newer and r['frameTick']==f['end'] and r['source']=='STUDIO_CURRENT_FRAME' and r['fresh'] is True,'old/stale app frame')
        require(r['requested'] in (0,25) and r['applied']==r['requested'],'requested pedal without applied receipt')
        expected=exact_tps_map(r['applied'])
        require(r['hostAppliedAdc2']==expected and f['hostInput']=={'source':'HOST_SLOT_INPUT','slot':q,'tick':f['start'],'adc2':expected},'host applied ADC2 does not match exact commit TPS mapping')
        adc=r['adc'];require(adc in f['adc'] and adc['channel']==2 and adc['raw']==expected and f['start']<=adc['start']<adc['tick']<f['end'],'pedal native response not confirmed')
        require(r['appliedAt']==f['start'] and r['requestAt']<=r['appliedAt'],'wrong input application window')
        h=r['map'];require(h in f['reads'] and h['id']==target['id'] and target['start']<=h['address']<target['end'] and h['pc'] in (0x36f0,0x3710,0x3722) and f['start']<=h['tick']<f['end'] and adc['tick']<=h['tick'],'map not a fresh qualified read after application')
        require(type(h['raw']) is int and 0<=h['raw']<=255 and h['source']=='NATIVE_H','model or stale map')
        if rom is not None:require(rom[h['address']-0x8000]==h['raw'],'H raw conflicts with stock ROM')
        rpm=r['rpm'];require(rpm==f['rpm'] and rpm['source']=='NATIVE_CD_RAW8' and type(rpm['raw']) is int and 0<=rpm['raw']<=255 and rpm['display']==rpm['raw']*40 and h['tick']<=rpm['tick']==f['end'],'RPM not fresh native CD')
        stages.append((r['applied'],rpm['display']));idx=q
    require([a for a,_ in stages]==[0,25,0],'missing exact A/B/A')
    off=p['off'];require(ident(off) and off['source']=='NATIVE_WORKER' and off['exit']==0 and off['slot']==len(native) and off['tick']==prev and off['line']==f'OFF {len(native)} {prev}','not a clean worker OFF')
    endpoint=ui['off']
    require(ident(endpoint) and endpoint['status']=='NO_FRESH' and endpoint['current'] is None and endpoint['liveReads']==[] and endpoint['rpm'] is None,'current data survived OFF')
    require(ui['afterOffFreshCount']==0,'late publish after OFF')
    return {'classification':'FIXTURE_CONTRACT_ONLY' if m['scope']=='FIXTURE_ONLY' else 'NATIVE_CAPTURE_STRUCTURE_PASS','modelSeconds':prev/m['nativeHz'],'pedalRpm':stages,'map':target['id'],'off':off['line']}

def disk(folder,worker,rom):
    p=Path(folder); m=json.loads((p/'manifest.json').read_bytes()); q={'manifest':m}
    # Load exact independent native, UI, map-index pin and terminal evidence files.
    for k in ('native','ui','map','off'):
        b=(p/(k+'.json')).read_bytes()
        require(hashlib.sha256(b).hexdigest()==m['sha256'][k],f'{k} receipt digest mismatch')
        q[k]=json.loads(b)
    return verify(q,worker,rom=Path(rom).read_bytes())

def fixture():
    run='fixture-not-live-1234'; e=1; worker='1'*64
    ident={'run':run,'epoch':e}
    f=[dict(ident,source='NATIVE_WORKER',slot=i,start=i*480000,end=(i+1)*480000,fault=False) for i in range(1506)]
    out=[]
    for i,ped,cd in [(1502,0,20),(1503,25,32),(1505,0,21)]:
        w=f[i];t=w['start'];adc=dict(channel=2,raw=exact_tps_map(ped),start=t+5,tick=t+20)
        h=dict(source='NATIVE_H',id=1,address=0xef17,pc=0x36f0,raw=40,tick=t+50)
        rpm=dict(source='NATIVE_CD_RAW8',raw=cd,display=cd*40,tick=w['end'])
        w.update(adc=[adc],reads=[h],rpm=rpm,hostInput=dict(source='HOST_SLOT_INPUT',slot=i,tick=t,adc2=exact_tps_map(ped)))
        out.append(dict(ident,slot=i,frameTick=w['end'],source='STUDIO_CURRENT_FRAME',fresh=True,requested=ped,applied=ped,requestAt=t-1,appliedAt=t,hostAppliedAdc2=exact_tps_map(ped),adc=adc,map=h,rpm=rpm))
    return dict(manifest=dict(ident,scope='FIXTURE_ONLY',workerSha=worker,romSha=FW,profile=PROFILE,nativeHz=12_000_000,hostCommit=HOST_COMMIT,tpsMap=TPS_MAP),native=f,ui=dict(aba=out,off=dict(ident,status='NO_FRESH',current=None,liveReads=[],rpm=None),afterOffFreshCount=0),map=dict(id=1,start=0xef0d,end=0xef1c),off=dict(ident,source='NATIVE_WORKER',exit=0,slot=len(f),tick=f[-1]['end'],line=f"OFF {len(f)} {f[-1]['end']}")),worker

def tests():
    x,w=fixture()
    result=verify(x,w,True)
    require(result['classification']=='FIXTURE_CONTRACT_ONLY','fixture promoted')
    require([exact_tps_map(a) for a in (0,25,100)]==[100,315,960],'exact mapping regression')
    def legacy_closed_raw0(y):
        r=y['ui']['aba'][0]; f=y['native'][r['slot']]
        r['hostAppliedAdc2']=f['hostInput']['adc2']=r['adc']['raw']=0
    cases=[
        ('old raw zero for closed TPS',legacy_closed_raw0),
        ('wrong mapping profile',lambda y:y['manifest'].update(tpsMap='old-zero-based')),
        ('host applied not the same as configured',lambda y:y['native'][1503]['hostInput'].update(adc2=250)),
        ('conversion distinct from host applied',lambda y:y['ui']['aba'][1]['adc'].update(raw=314)),
        ('foreign',lambda y:y['ui']['aba'][1].update(run='not-this-run')),
        ('cached',lambda y:y['ui']['aba'][1].update(frameTick=y['ui']['aba'][0]['frameTick'])),
        ('model rpm',lambda y:y['ui']['aba'][1]['rpm'].update(source='MODEL_RPM')),
        ('archive map',lambda y:y['ui']['aba'][1]['map'].update(source='ARCHIVE')),
        ('forged read',lambda y:y['ui']['aba'][1].update(map=dict(y['ui']['aba'][1]['map'],raw=8))),
        ('pre application',lambda y:y['ui']['aba'][1]['map'].update(tick=y['ui']['aba'][1]['appliedAt']-1)),
        ('stale map before ADC',lambda y:y['ui']['aba'][1]['map'].update(tick=y['ui']['aba'][1]['appliedAt']+10)),
        ('stale RPM',lambda y:y['ui']['aba'][1]['rpm'].update(tick=y['ui']['aba'][0]['frameTick'])),
        ('false pedal',lambda y:y['ui']['aba'][1]['adc'].update(raw=0)),
        ('worker substituted',lambda y:y['manifest'].update(workerSha='2'*64)),
        ('skip frame',lambda y:y['native'][1300].update(start=1)),
        ('bad OFF',lambda y:y['off'].update(exit=3)),
        ('stale after off',lambda y:y['ui']['off'].update(rpm=800)),
        ('late frame after off',lambda y:y['ui'].update(afterOffFreshCount=1)),
        ('small run',lambda y:y.update(native=y['native'][:1500])),
    ]
    for name,bad in cases:
        y=copy.deepcopy(x);bad(y)
        try:verify(y,w,True)
        except ValueError:continue
        raise AssertionError(name)
    try:verify(x,w)
    except ValueError:pass
    else:raise AssertionError('fixture normal path')
    return dict(result,negativeTests=len(cases)+1)

if __name__=='__main__':
    ap=argparse.ArgumentParser(description=__doc__);ap.add_argument('--self-test',action='store_true');ap.add_argument('--receipts');ap.add_argument('--worker-sha');ap.add_argument('--rom')
    args=ap.parse_args()
    try:
        if args.self_test: result=tests()
        else:
            require(args.receipts and args.worker_sha and args.rom,'--receipts, --rom and independently known --worker-sha required')
            result=disk(args.receipts,args.worker_sha,args.rom)
    except (ValueError,KeyError,IndexError,TypeError,OSError) as e:
        print(json.dumps({'classification':'BLOCKED_NATIVE_PROFILE_OR_INVALID_RECEIPT','reason':str(e)}))
        sys.exit(1)
    print(json.dumps(result,sort_keys=True))
