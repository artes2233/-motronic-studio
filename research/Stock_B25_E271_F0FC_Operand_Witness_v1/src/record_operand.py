#!/usr/bin/env python3
"""Pin the accepted stock FreshBridge base, add passive-only model telemetry, re-run the two controls and experiment."""
from pathlib import Path
import argparse,hashlib,io,json,os,resource,subprocess,zipfile
BRIDGE_SHA='d7cf0dedc7c46b2bf832a9c3d00357f8b2d5370cc1987437fe080292f36d3539'
TESTER_SHA='5ef6fb3086cc55826ac481187a6046855394bd49cff825a5e1d75b59c44b0288'
ROM='57302f5be00760fae50a1a4e033a19ba7206b0709201f44d5e21f086f4536822'
MASK='5923ed1baf97bf52dcd9b01f62e9414239412af846ad310ae63c539a473e61b8'
NAMES=('core58.inc','board.inc','bounded.inc','bench_bounded.cpp')
LANES=('control_A1','control_A2','treatment_ABA')
def need(v,msg):
 if not v:raise ValueError(msg)
def h(b):return hashlib.sha256(b).hexdigest()
def pin(p,expected,max_bytes):
 need(p.is_file() and p.stat().st_size<=max_bytes,'UNEXPECTED_INPUT_FILE')
 b=p.read_bytes();need(h(b)==expected,'INPUT_SHA_MISMATCH:'+p.name)
 return b
def rep(s,x,y,count=1):
 need(s.count(x)==count,'UNEXPECTED_PINNED_SOURCE_CONTEXT')
 return s.replace(x,y)
def lim():
 resource.setrlimit(resource.RLIMIT_CPU,(12,12))
 resource.setrlimit(resource.RLIMIT_AS,(768*1024*1024,768*1024*1024))
 resource.setrlimit(resource.RLIMIT_CORE,(0,0))
 resource.setrlimit(resource.RLIMIT_FSIZE,(4*1024*1024,4*1024*1024))
def raw(p,b):p.write_bytes(b)
def json_out(p,v):raw(p,(json.dumps(v,ensure_ascii=False,indent=2)+'\n').encode())
def apply_core(s):
 a='void (*ram_observer)(u64,u16,u16,u8,bool)=nullptr;'
 s=rep(s,a,a+'\nvoid (*link_fetch)(u64,u16)=nullptr;\nvoid (*link_byte)(u64,u16,u16,u16,u8,u8,bool)=nullptr;')
 s=rep(s,'u8 any_r8(u16 a){','u8 any_r8(u16 a){const u16 link_requested=a;')
 s=rep(s,'return a==0?0:mem[a];} u16 any_r16','if(link_byte)link_byte(cycles,PPC,link_requested,a,mem[a],a==0?0:mem[a],false);return a==0?0:mem[a];} u16 any_r16')
 s=rep(s,'void any_w8(u16 a,u8 v){','void any_w8(u16 a,u8 v){const u16 link_requested=a;')
 s=rep(s,'{mem[a]=v;if(adc_ram_watch(a))','{if(link_byte)link_byte(cycles,PPC,link_requested,a,mem[a],v,true);mem[a]=v;if(adc_ram_watch(a))')
 s=rep(s,'PPC = PC;\n\tif(debugger_enabled())','PPC = PC;\n\tif(link_fetch)link_fetch(cycles,PPC);\n\tif(debugger_enabled())',2)
 return s
def runner(s):
 s=rep(s,'#include "bounded.inc"','#include "bounded.inc"\n#include "operand_tap.inc"')
 a=' c.device_reset();c.mux_enabled=false;c.uart_factor=16;c.echo=false;'
 s=rep(s,a,a+'''
 c.link_byte=witness_byte;c.link_fetch=witness_fetch;
 operand_steps.open(dir/"operand_steps.csv");
 operand_steps<<"step;tick_before;tick_fetch;tick_after;fetched;requested_pc;fetched_pc;ppc_after;next_pc\\n";
 operand_bytes.open(dir/"operand_bytes.csv");
 operand_bytes<<"seq;step;tick;phase;ppc;requested_addr;effective_addr;kind;old_raw;value_raw\\n";
''')
 s=rep(s,'  step(c);++n;','  witness_begin(n+1,t,p);step(c);++n;witness_end(c);')
 a=' if(!equal(rom.begin(),rom.end(),c.mem.begin()+32768))throw runtime_error("stock ROM bytes changed");'
 s=rep(s,a,a+'\n if(!equal(mask.begin(),mask.end(),c.mem.begin()+8192))throw runtime_error("stock mask bytes changed");\n operand_steps.finish();operand_bytes.finish();')
 return s
def members(z):
 return {(n):z.read(n) for n in z.namelist() if n.startswith('observed/')}
def main():
 p=argparse.ArgumentParser(description=__doc__)
 for k in ('bridge','tester','rom','mask','out'):p.add_argument('--'+k,required=True,type=Path)
 a=p.parse_args();bridge=pin(a.bridge,BRIDGE_SHA,8*1024*1024);tester=pin(a.tester,TESTER_SHA,8*1024*1024)
 rom=pin(a.rom,ROM,32768);mask=pin(a.mask,MASK,8192);need(len(rom)==32768 and len(mask)==8192,'STOCK_INPUT_LENGTH')
 out=a.out.resolve();out.mkdir(mode=0o700)
 src=out/'source';src.mkdir()
 evidence=out/'evidence';evidence.mkdir()
 tap=Path(__file__).with_name('operand_tap.inc').read_bytes()
 srcpins={}
 with zipfile.ZipFile(io.BytesIO(bridge)) as z:
  need(z.testzip() is None,'BRIDGE_CRC')
  expected={n.removeprefix('./'):sha for sha,n in (x.split(maxsplit=1) for x in z.read('SHA256SUMS').decode().splitlines())}
  for n in NAMES:
   b=z.read('observer_src/'+n);need(h(b)==expected['observer_src/'+n],'BASE_SOURCE_PIN')
   srcpins[n]=h(b)
   code=apply_core(b.decode()) if n=='core58.inc' else runner(b.decode()) if n=='bench_bounded.cpp' else None
   raw(src/n,code.encode() if code is not None else b)
 raw(src/'operand_tap.inc',tap)
 worker=out/'stock_readonly_observer'
 cpp=src/'bench_bounded.cpp'
 cmd=['g++','-O2','-std=c++17',str(cpp),'-o',str(worker)]
 cc=subprocess.run(cmd,stdin=subprocess.DEVNULL,capture_output=True,timeout=60,check=False)
 need(cc.returncode==0,'OBSERVER_BUILD:'+cc.stderr.decode('utf-8',errors='replace')[:4000])
 version=subprocess.run(['g++','--version'],capture_output=True,text=True,check=True,timeout=10).stdout.splitlines()[0]
 A={}
 with zipfile.ZipFile(io.BytesIO(tester)) as parent:
  need(parent.testzip() is None,'TESTER_CRC')
  for lane in LANES:
   zbytes=parent.read('runs/'+lane+'/capture.zip')
   receipt=json.loads(parent.read('runs/'+lane+'/launcher_receipt.json'))
   need(h(zbytes)==receipt['export_sha256'],'BASELINE_CAPTURE_RECEIPT')
   with zipfile.ZipFile(io.BytesIO(zbytes)) as z:
    ma=z.read('manifest.json');m=json.loads(ma)
    need(h(ma)==receipt['manifest_sha256'] and m['rom_sha256']==ROM and m['mask_sha256']==MASK and m['run_id']==receipt['run_id'],'BASELINE_PROFILE')
    tape=z.read('input_tape.csv');need(h(tape)==m['files']['input_tape.csv']['sha256'],'BASELINE_TAPE')
    stop=int(m['terminal']['requested_horizon'])
    p=evidence/lane;p.mkdir()
    case=p/'worker_outputs';case.mkdir()
    raw(p/'input_tape.csv',tape)
    with (p/'worker_stdout.txt').open('xb') as stdout:
     run=subprocess.run([str(worker),str(a.rom.resolve()),str(a.mask.resolve()),str(p/'input_tape.csv'),str(case),str(stop)],
      cwd=out,stdin=subprocess.DEVNULL,stdout=stdout,stderr=subprocess.STDOUT,
      timeout=18,check=False,env={'LC_ALL':'C','LANG':'C'},preexec_fn=lim,close_fds=True,start_new_session=True)
    need(run.returncode==0,'STOCK_WITNESS_RUN_FAILED:'+lane)
    pin(a.rom,ROM,32768);pin(a.mask,MASK,8192)
    unchanged={}
    for n,b in members(z).items():
     got=(case/Path(n).name).read_bytes()
     need(got==b,'OBSERVER_CHANGED_EXISTING_ROLE:'+lane+':'+n)
     unchanged[n]=h(b)
    need(len(unchanged)==12 and (p/'worker_stdout.txt').read_bytes()==(case/'summary.txt').read_bytes(),'BASELINE_SUMMARY_JOIN')
    each={}
    for n in ('operand_steps.csv','operand_bytes.csv'):
     b=(case/n).read_bytes();need(0<len(b)<=4*1024*1024,'OPERAND_ROLE_BOUND')
     each[n]={'sha256':h(b),'bytes':len(b),'rows':len(b.splitlines())-1}
    A[lane]={'stock_input_run_id':m['run_id'],'stock_input_capture_sha256':h(zbytes),'input_tape_sha256':h(tape),
      'native_role_hashes_identical_to_published_tester':unchanged,'native_role_count_identical':12,
      'new_passive_observer_rows':each,'model_worker_exit':run.returncode,
      'provenance':'NEW_STOCK_VM_RUN_WITH_EXTRA_PASSIVE_HOST_OBSERVATION'}
  need(len(A)==3,'EXPECTED_LANES')
 need(A['control_A1']['new_passive_observer_rows']==A['control_A2']['new_passive_observer_rows'],'CONTROL_A_A_OBSERVER_DIFFER')
 summary={'scope':'FIXED_STOCK_B25_VIRTUAL_RUNS_OFFLINE_READ_ONLY_OBSERVER','rom_sha256':ROM,'mask_sha256':MASK,
  'base_freshbridge_sha256':BRIDGE_SHA,'base_tester_sha256':TESTER_SHA,'base_source_sha256':srcpins,
  'extra_host_observer_sha256':h(worker.read_bytes()),'observer_module_sha256':h(tap),'compiler':version,'watch_model_ticks':[2700000,2900000],
  'no_physical_ecu':True,'no_rom_changes':True,'no_external_transport':True,'runs':A}
 json_out(out/'witness_run_manifest.json',summary)
 print(json.dumps({k:v['new_passive_observer_rows'] for k,v in A.items()}))
if __name__=='__main__':main()

