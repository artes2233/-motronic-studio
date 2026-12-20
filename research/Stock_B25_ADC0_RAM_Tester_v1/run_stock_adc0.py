#!/usr/bin/env python3
"""Run only the pinned stock B25 ADC0 experiment using the accepted bounded FreshBridge.

No device transport, network listeners, patching, arbitrary memory interface, or writes to the original images.
"""
import argparse,hashlib,importlib,io,json,os,stat,sys,zipfile
from pathlib import Path

PIN={'bridge':'d7cf0dedc7c46b2bf832a9c3d00357f8b2d5370cc1987437fe080292f36d3539',
     'rom':'57302f5be00760fae50a1a4e033a19ba7206b0709201f44d5e21f086f4536822',
     'mask':'5923ed1baf97bf52dcd9b01f62e9414239412af846ad310ae63c539a473e61b8',
     'observer':'ccdd7761bd94b1a430c5d22aa7ac3ba4156a0273ab73e37d56ba2d9ebcef8416'}
REQUIRED=('backend/observer','backend/fresh_bridge.py','backend/run405.py','backend/full_journal_shared.py','backend/native_ui_window_shared.py')

def need(cond,msg):
    if not cond:raise ValueError(msg)
def h(b):return hashlib.sha256(b).hexdigest()
def rd(p,limit):
    p=Path(p);need(stat.S_ISREG(p.lstat().st_mode),'REGULAR_FILE_REQUIRED')
    with p.open('rb') as f:b=f.read(limit+1)
    need(len(b)<=limit,'INPUT_LIMIT')
    return b
def j(b):return json.loads(b.decode('utf-8'))
def enc(v):return (json.dumps(v,ensure_ascii=False,indent=2)+'\n').encode('utf-8')
def put(p,b):
    with p.open('xb') as f:f.write(b)
def check_configs(x):
    need(type(x) is dict and set(x)=={'control','treatment'},'SCENARIO_SET')
    a,b=x['control'],x['treatment']
    expected={'schema','adc_raw10','duration_model_cycles','phase_enabled','rpm_nominal','steps'}
    need(type(a) is dict and type(b) is dict and set(a)==set(b)==expected,'SCENARIO_FIELDS')
    need(a['steps']==[] and type(b['steps']) is list and len(b['steps'])==2,'SCENARIO_A_B_A')
    need({k:a[k] for k in a if k!='steps'}=={k:b[k] for k in b if k!='steps'},'SCENARIO_START_IDENTITY')
    need(type(a['adc_raw10']) is list and len(a['adc_raw10'])==8 and all(type(v) is int and 0<=v<=1023 for v in a['adc_raw10']),'SCENARIO_INITIAL_ADC')
    for v in b['steps']:
        need(type(v) is dict and set(v)=={'adc_channel','cycle','raw10'} and type(v['adc_channel']) is int and v['adc_channel']==0 and
             type(v['cycle']) is int and type(v['raw10']) is int and 0<=v['raw10']<=1023,'ADC0_ONLY')
    x,y=b['steps']
    need(type(a['duration_model_cycles']) is int and 0<x['cycle']<y['cycle']<a['duration_model_cycles'] and
         x['raw10']!=a['adc_raw10'][0]==y['raw10'],'SCENARIO_A_B_A')
    return a,b
def published_config(a,b):
    rows={}
    for name,f,digest in (
        ('control',a,'a465e6430a2e0f63637dcbf03beaaa10f84b03c9d3c7f5f1a303c66a2f97d35d'),
        ('treatment',b,'1bd914831021241f56b47318f35cc4cba472b3502955c945b3aacb613afccf59')):
        source=rd(f,16*1024*1024);need(h(source)==digest,'ARCHIVED_SCENARIO_PIN')
        with zipfile.ZipFile(io.BytesIO(source)) as z:
            need(z.getinfo('scenario.json').file_size<16384,'ARCHIVED_SCENARIO_SIZE')
            rows[name]=j(z.read('scenario.json'))
    check_configs(rows);return rows
def get_bridge(archive,target):
    b=rd(archive,8*1024*1024);need(h(b)==PIN['bridge'],'BRIDGE_PIN')
    target.mkdir(mode=0o700)
    with zipfile.ZipFile(io.BytesIO(b)) as z:
        need(z.testzip() is None,'BRIDGE_CRC')
        checks={name.removeprefix('./'):hex for hex,name in (line.split(maxsplit=1) for line in z.read('SHA256SUMS').decode().splitlines())}
        for n in REQUIRED:
            need(z.getinfo(n).file_size<=512000,'BRIDGE_MEMBER_LIMIT')
            v=z.read(n);need(h(v)==checks[n],'BRIDGE_MEMBER_PIN:'+n)
            if n.endswith('/observer'):need(h(v)==PIN['observer'],'OBSERVER_PIN')
            put(target/Path(n).name,v)
    sys.dont_write_bytecode=True;sys.path.insert(0,str(target.resolve()))
    v=importlib.import_module('fresh_bridge')
    need(Path(v.__file__).resolve()==target.resolve()/'fresh_bridge.py' and v.ROM_SHA==PIN['rom'] and v.MASK_SHA==PIN['mask'] and v.WORKER_SHA==PIN['observer'],'BRIDGE_PROFILE')
    return v
def main():
    q=argparse.ArgumentParser(description=__doc__)
    for n in ('bridge','rom','mask','out'):q.add_argument('--'+n,required=True,type=Path)
    q.add_argument('--scenario-file',type=Path)
    q.add_argument('--published-control',type=Path);q.add_argument('--published-treatment',type=Path)
    q.add_argument('--wrong-profile-test-rom',type=Path)
    a=q.parse_args()
    rb=rd(a.rom,32768);mb=rd(a.mask,8192);need(len(rb)==32768 and h(rb)==PIN['rom'] and len(mb)==8192 and h(mb)==PIN['mask'],'STOCK_PROFILE_REQUIRED')
    if a.scenario_file and not a.published_control and not a.published_treatment:configs=j(rd(a.scenario_file,32768))
    elif not a.scenario_file and a.published_control and a.published_treatment:configs=published_config(a.published_control,a.published_treatment)
    else:raise ValueError('USE_SCENARIO_FILE_OR_EXACT_PUBLISHED_PAIR')
    A,T=check_configs(configs)
    out=a.out;out.mkdir(mode=0o700,exist_ok=False)
    put(out/'scenarios.json',enc(configs))
    bridge=get_bridge(a.bridge,out/'fixed_bridge')
    private=out/'private_stock';private.mkdir(mode=0o700)
    worker=out/'fixed_bridge'/'observer'
    rejected=None
    if a.wrong_profile_test_rom:
        wrong=rd(a.wrong_profile_test_rom,32768)
        need(len(wrong)==32768 and h(wrong)!=PIN['rom'],'NEGATIVE_INPUT_MUST_DIFFER')
        n=out/'negative_profile';n.mkdir(mode=0o700)
        try: bridge.FreshBridge(n,worker,a.wrong_profile_test_rom,a.mask)
        except ValueError as e:
            need(str(e).startswith('PIN_MISMATCH:') and not list(n.iterdir()),'WRONG_PROFILE_SIDE_EFFECT')
            rejected={'status':'REJECTED_BEFORE_WORKER_START','input_sha256':h(wrong)}
        else:raise ValueError('WRONG_PROFILE_ACCEPTED')
    b=bridge.FreshBridge(private,worker,a.rom,a.mask)
    runs={}
    for name,c in [('control_A1',A),('control_A2',A),('treatment_ABA',T)]:
        x=b.run(c);capture=b.current
        d=out/name;d.mkdir(mode=0o700)
        z=d/'capture.zip';r=d/'launcher_receipt.json'
        put(z,capture.export());put(r,enc(capture.receipt))
        verified=bridge.verify_bundle(z,j(rd(r,8192)))
        manifest=x['manifest']
        need(x['mode']=='FRESH_STOCK_B25_VM','FRESH_STOCK_MODE')
        runs[name]={'run_id':capture.ids['run_id'],'export_sha256':h(rd(z,16*1024*1024)),'receipt_sha256':h(rd(r,8192)),
          'source_mode':x['mode'],'terminal':capture.proof,'native_verification_status':verified.get('status','verified')}
    b.close()
    need(rd(a.rom,32768)==rb and rd(a.mask,8192)==mb,'SOURCE_IMAGES_MUTATED')
    def roles(name):
        with zipfile.ZipFile(out/name/'capture.zip') as z:
            return {n:h(z.read(n)) for n in z.namelist() if n in {'scenario.json','input_tape.csv'} or n.startswith('observed/')}
    a1=roles('control_A1');a2=roles('control_A2')
    need(a1==a2 and len(a1)==14,'CONTROL_A_A_MISMATCH')
    rpt={'schema':'motronic405.stock-b25-adc0-run-set.v1','scope':'FRESH_STOCK_B25_VM_OFFLINE_NO_DEVICE',
         'rom_sha256':PIN['rom'],'mask_sha256':PIN['mask'],'bridge_sha256':PIN['bridge'],'worker_sha256':PIN['observer'],
         'originals_exact':True,'control_a_a_same_role_count':len(a1),'control_a_a_sha256':a1,
         'reset_marker_verified_in_existing_bridge':True,'whole_initial_ram_snapshot':False,
         'wrong_profile_negative':rejected,'runs':runs}
    put(out/'run_set.json',enc(rpt));print(json.dumps(rpt,ensure_ascii=False))

if __name__=='__main__':main()

