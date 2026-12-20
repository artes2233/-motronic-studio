#!/usr/bin/env python3
"""Reopen two specified archives; observe only native 6002 writes in one fixed R3 mode."""
from __future__ import annotations
import argparse,csv,difflib,hashlib,io,json,os,pathlib,re,shutil,subprocess,uuid,zipfile

BRIDGE='f4cb808d9fce2bc1d846a0cd051d7fcb0c1eaadfc3b9bf04911bda222b48c876'
MATRIX='b23f7b7919959330cc9d405a494cbde6deb833bc4cdbed1756d0b7a12882528a'
ROM='57302f5be00760fae50a1a4e033a19ba7206b0709201f44d5e21f086f4536822'
MASK='5923ed1baf97bf52dcd9b01f62e9414239412af846ad310ae63c539a473e61b8'
B20='e211d46693c03002f74ff6abf4e817d5052e3d758e60141bd312881912644c44'
CORE='9b187a44bfdc9a9ef85ead280b9c55b713756470071bd056a277cbcff9e7c963'
BOARD='43dccd6ef6a438e6463002542cb2c17f35a0d325111331a8c3b0534151f07a9b'
HOST='e207798d99fc1e13588d67573ec08ef3b211e23665013b5ba96fb96c45b8520d'
GUARD='32fe6322fa9334ad9fe117cab1f721e75191071da6f940bd2184fd3ff50b0db3'
PRG='e92eeb2b994374e2b6621f5ae73211724488f38ccac21206eea9a2353e5ee47b'
RUNNER='018cd09359277cfc18ad6c99873430b4a075f8bc04c14eed090e2c4e916d9aa7'
SCENARIO='bench_load_targets'
REFERENCE='evidence/r3/bench_load_levels/'
NAMES={'STATUS_LMM_VOLT','STATUS_DKP_VOLT','STATUS_UBATT','STATUS_L_SONDE',
       'STATUS_MOTORDREHZAHL','STATUS_ZUENDWINKEL','STATUS_AN_LUFTTEMPERATUR','STATUS_MOTORTEMPERATUR'}
FILES=('7951.bin','mask.bin','DME31.prg','dme31.py','normal_dme31.json','prg_named_scale.py',
       'board.inc','core58.inc','engine_physics.py','engine_dme31_bridge.py','guard_offline.py','stock_405_model_host.cpp')
HASH=dict(zip(('7951.bin','mask.bin','DME31.prg','board.inc','core58.inc','engine_dme31_bridge.py','guard_offline.py','stock_405_model_host.cpp'),
       (ROM,MASK,PRG,BOARD,CORE,RUNNER,GUARD,HOST)))
LIMIT=8192
S=lambda b:hashlib.sha256(b).hexdigest()
ENV={'PATH':'/usr/bin:/bin','LC_ALL':'C','PYTHONDONTWRITEBYTECODE':'1'}
LOCAL_JSON=lambda x:(json.dumps(x,ensure_ascii=False,sort_keys=True,indent=2,allow_nan=False)+'\n').encode()
EVENT_LINE=re.compile(rb'WB6002,([0-9]{1,12}),([0-9A-F]{4}),([0-9]{1,3})\n')
END_LINE=re.compile(rb'WB6002_END,([0-9]{1,9}),([01])\n')
CB=r'''// Host diagnostic only: publish actual writes to one fixed virtual bus address.
static unsigned wb6002_seen=0;
static bool wb6002_io_error=false;
static void wb6002_observe(u64 tick,u16 pc,u16 address,u8 value,bool write){
 if(!write||address!=0x6002)return;
 ++wb6002_seen;
 if(wb6002_seen>8192u)return;
 if(std::fprintf(stderr,"WB6002,%llu,%04X,%u\n",static_cast<unsigned long long>(tick),
      static_cast<unsigned>(pc),static_cast<unsigned>(value))<0)wb6002_io_error=true;
}
'''
def must(ok,tag):
 if not ok:raise ValueError(tag)
def put(p,b):
 with p.open('xb') as f:f.write(b)
def read_json(p):return json.loads(p.read_bytes())
def checked_archive(path,digest):
 b=path.read_bytes()
 must(S(b)==digest,f'ARCHIVE_IDENTITY_{path.name}')
 z=zipfile.ZipFile(io.BytesIO(b))
 must(z.testzip() is None,'ZIP_CRC')
 m=[line.split(maxsplit=1) for line in z.read('SHA256SUMS.txt').decode('ascii').splitlines()]
 must(len(m)+1==len(z.namelist())==len(set(z.namelist())),'ZIP_MEMBER_COUNT')
 must(all(S(z.read(n))==sha for sha,n in m),'ZIP_MEMBERS_SHA')
 return z,len(m)
def instrument(host):
 text=host.decode('ascii')
 a='#include <iomanip>\n'
 b='static ofstream wire;\n'
 c=' c.device_reset();c.echo=false;c.serial_observer=serial_record;c.mux_enabled=true;c.external_p23=1;\n'
 d='   cout<<"CLOSED "<<c.cycles<<endl;return 0;\n'
 for x in (a,b,c,d):must(text.count(x)==1,'ONE_HOST_ANCHOR')
 text=text.replace(a,a+'#include <cstdio>\n',1).replace(b,b+CB,1)
 text=text.replace(c,c+' c.observer=wb6002_observe;\n',1)
 text=text.replace(d,'   std::fprintf(stderr,"WB6002_END,%u,%u\\n",wb6002_seen,\n'
    '      static_cast<unsigned>(wb6002_io_error||std::ferror(stderr)));\n'+d,1)
 return text.encode('ascii')
def select_rows(log,close_tick):
 seen=None; events=[]; raw=[]; passthrough=[]
 for line in log.splitlines(keepends=True):
  if line.startswith(b'WB6002,'):
   m=EVENT_LINE.fullmatch(line)
   must(m is not None and seen is None,'MALFORMED_OR_POST_END_EVENT')
   t=int(m[1]); pc=m[2].decode('ascii'); val=int(m[3])
   must(0<=val<=255 and t<close_tick and (not events or t>=events[-1][0]),'RANGE_OR_ORDER')
   events.append((t,pc,val));raw.append(line)
  elif line.startswith(b'WB6002_END'):
   m=END_LINE.fullmatch(line)
   must(m is not None and seen is None and m[2]==b'0','DUPLICATE_OR_FAILED_END')
   seen=int(m[1]);raw.append(line)
  else:
   must(not line.startswith(b'WB6002'),'UNKNOWN_6002_RECORD')
   passthrough.append(line)
 must(seen is not None and seen<=LIMIT and seen==len(events),'INCOMPLETE_OR_CAPPED_WITNESS')
 return events,b''.join(raw),b''.join(passthrough)
def hfiles(dir):
 return {n:S((dir/n).read_bytes()) for n in FILES}
def view(root,name,files,observer,wrongkind=None,wrongfile=None):
 dst=root/name;dst.mkdir()
 for n,b in files.items():
  d=dst/n
  if wrongkind==n:
   d.symlink_to(wrongfile.resolve(strict=True));continue
  put(d,instrument(b) if observer and n=='stock_405_model_host.cpp' else b)
 return dst
def guarded_run(code,destination):
 # Same guard as the published R3 wrapper; no alternative ports, subprocess channel or input tape.
 argv=['/usr/bin/python3','-B',str(code/'guard_offline.py'),'/usr/bin/python3','-B',
       str(code/'engine_dme31_bridge.py'),str(destination),'--quick','--scenario',SCENARIO]
 return subprocess.run(argv,cwd=code,env=ENV,stdin=subprocess.DEVNULL,
                       stdout=subprocess.PIPE,stderr=subprocess.PIPE,timeout=120)
def require_guard_refusal(where,out,field):
 p=guarded_run(where,out)
 must(p.returncode!=0 and not out.exists() and f'INPUT_PIN {field}'.encode() in p.stderr,f'WRONG_PROFILE_NOT_REJECTED_{field}')
 return {'exit_status':p.returncode,'stage':f'INPUT_PIN {field}','output_directory_created':False,'before_worker_compile':True}
def run_check(p,dst):
 if p.returncode!=0:
  found=dst/'active_A1'/'run.json'
  detail=read_json(found).get('failure') if found.is_file() else p.stderr.decode(errors='replace')[-1200:]
  raise ValueError(f'FRESH_SESSION_NOT_ACCEPTED {detail}')
 art=dst/'active_A1'; z=read_json(art/'run.json')
 rec=read_json(dst/'receipt.json')
 must(z['status']=='PASS' and z['scope']=='NEW_STOCK_VIRTUAL_RUNTIME_NO_CAR_NO_REPLAY' and z['scenario']==SCENARIO,'FRESH_STATUS')
 must(rec['source_pins']['7951.bin']==ROM and rec['source_pins']['mask.bin']==MASK,'PROFILE_PINS')
 jobs={}
 for line,row in enumerate(z['dme31_status_observations']):
  must(row['slot']==line,'FRESH_NATIVE_SLOT_ORDER')
  jobs[row['job']]=jobs.get(row['job'],0)+1
 must(jobs=={k:15 for k in NAMES},'EIGHT_NAMED_EXACT_COUNT')
 must(z['native_close_tick']>z['dme31_status_observations'][-1]['response_tick'],'CLOSE_AFTER_RESPONSE')
 must(z['native_end'].endswith(',ROM_UNCHANGED,MASK_UNCHANGED') and z['native_end'].startswith('MODEL_END,120,'),'STOCK_CHECK_AT_CLOSE')
 must(len(z['native_cpu_windows'])==121 and not any(any(c[k] for k in ('reset','watchdog','hsi_drops','overruns','collisions')) for c in z['native_cpu_windows']),'FAULTLESS_CPU')
 return art,z,rec,jobs
def negative_cases(log,t):
 tests={
  'missing_end': b'WB6002,10,CFDE,1\n',
  'short_write': b'WB6002,10,CFDE,1\nWB6002_END,2,0\n',
  'logger_error': b'WB6002,10,CFDE,1\nWB6002_END,1,1\n',
  'wrong_byte': b'WB6002,10,CFDE,256\nWB6002_END,1,0\n',
  'reordered': b'WB6002,20,CFDE,1\nWB6002,10,CFDE,1\nWB6002_END,2,0\n',
  'later_than_close': f'WB6002,{t},CFDE,1\nWB6002_END,1,0\n'.encode('ascii'),
  'extra_after_end': b'WB6002_END,0,0\nWB6002,10,CFDE,0\n',
 }
 for name,data in tests.items():
  try:select_rows(data,t)
  except ValueError: pass
  else:raise ValueError(f'TEST_NEGATIVE_ACCEPTED_{name}')
 return sorted(tests)
def main():
 pa=argparse.ArgumentParser(description=__doc__)
 pa.add_argument('--bridge-zip',type=pathlib.Path,required=True)
 pa.add_argument('--r3-zip',type=pathlib.Path,required=True)
 pa.add_argument('--known-stock-b20-rom',type=pathlib.Path)
 pa.add_argument('--new-dir',type=pathlib.Path,required=True)
 a=pa.parse_args()
 base,base_count=checked_archive(a.bridge_zip,BRIDGE)
 r3,r3_count=checked_archive(a.r3_zip,MATRIX)
 acc=json.loads(r3.read('MATRIX_ACCEPTANCE.json'))
 must(acc['main_bridge_archive_sha256']==BRIDGE,'R3_TIED_TO_BRIDGE')
 files={n:r3.read('tools/r3/'+n) for n in FILES}
 must(all(S(files[n])==h for n,h in HASH.items()),'R3_PINS')
 must(all(files[n]==base.read(n) for n in ('7951.bin','mask.bin','DME31.prg','board.inc','core58.inc','guard_offline.py')),'BASE_IMMUTABLE_PARITY')
 root=a.new_dir.resolve();root.mkdir(mode=0o700)
 export=root/'portable';export.mkdir()
 if a.known_stock_b20_rom:
  must(S(a.known_stock_b20_rom.read_bytes())==B20,'NEGATIVE_EXPECTS_VERIFIED_B20')
 pts={}
 clean=view(root,'control_host',files,False)
 changed=view(root,'observe_host',files,True)
 vh0=hfiles(clean);vh1=hfiles(changed)
 must([k for k in FILES if vh0[k]!=vh1[k]]==['stock_405_model_host.cpp'],'HOST_ONLY_DIFFERENCE')
 patch=''.join(difflib.unified_diff(files['stock_405_model_host.cpp'].decode().splitlines(keepends=True),
         (changed/'stock_405_model_host.cpp').read_text().splitlines(keepends=True),
         fromfile='a/stock_405_model_host.cpp',tofile='b/stock_405_model_host.cpp')).encode()
 put(export/'observer_6002.patch',patch)
 # Negative profile checks cannot reach compilation; they link immutable input files in disposable source views.
 other=a.known_stock_b20_rom or (clean/'mask.bin')
 neg=view(root,'wrong_rom_profile',files,True,'7951.bin',other)
 pts['rom']=require_guard_refusal(neg,root/'must_not_exist_rom','7951.bin')
 pts['rom']['alternate_input_sha256']=S(other.read_bytes())
 neg2=view(root,'wrong_mask_profile',files,True,'mask.bin',clean/'7951.bin')
 pts['mask']=require_guard_refusal(neg2,root/'must_not_exist_mask','mask.bin')
 pts['mask']['alternate_input_sha256']=ROM
 print(json.dumps({'guard_negative':pts}),flush=True)
 first=root/'control';second=root/'observed'
 cp=guarded_run(clean,first);ctrl,z0,c0,j0=run_check(cp,first)
 print(json.dumps({'no_observer_close_tick':z0['native_close_tick'],'named':sum(j0.values())}),flush=True)
 op=guarded_run(changed,second);obs,z1,c1,j1=run_check(op,second)
 print(json.dumps({'observer_close_tick':z1['native_close_tick'],'named':sum(j1.values())}),flush=True)
 must(vh0==hfiles(clean) and vh1==hfiles(changed),'SOURCE_IDENTITIES_AFTER_RUN')
 must(z0==z1 and j0==j1 and c0['source_pins']==c1['source_pins'],'PAIR_STATUS_IDENTITY')
 close_tick=z1['native_close_tick']
 log1=(obs/'native.log').read_bytes()
 rows,proof,rest=select_rows(log1,close_tick)
 must(rest==(ctrl/'native.log').read_bytes(),'STDERR_UNCHANGED_EXCEPT_PASSIVE_LINES')
 names=('diagnostic.csv','native_wire.csv','plant_inputs.csv','fixed_boot_input.csv','run.json','native.log')
 equality={}
 for name in names:
  x=(ctrl/name).read_bytes();y=rest if name=='native.log' else (obs/name).read_bytes()
  must(x==y,f'PAIR_BYTE_PARITY_{name}')
  equality[name]={'paired_sha256':S(x),'bytes':len(x),'matches_published_r3_same_mode':x==r3.read(REFERENCE+name)}
 run='WB6002_'+uuid.uuid4().hex
 with (export/'fresh_6002.csv').open('x',newline='',encoding='ascii') as f:
  w=csv.writer(f,lineterminator='\n')
  w.writerow(('run','model_tick','PC','value_u8','source'))
  w.writerows((run,t,pc,v,'NEW_STOCK_B25_CPU_BUS_WRITE_6002') for t,pc,v in rows)
 put(export/'native_6002.log',proof)
 ntests=negative_cases(log1,close_tick)
 cfde=[x for x in rows if x[1]=='CFDE']
 must(not cfde or all(a[0]<b[0] for a,b in zip(cfde,cfde[1:])),'CFDE_STRICT_TEMPORAL_ORDER')
 receipt={'status':'PASS_FRESH_6002' if len(rows)>=2 else 'NOT_OBSERVED_AT_REQUIRED_COUNT',
  'scope':'HOST_ONLY_VIRTUAL_STOCK_NO_PHYSICAL_SEND_NO_REPLAY',
  'new_cpu_runs':2,'case':SCENARIO,'observed_run':run,
  'sources':{'bridge_archive_sha256':BRIDGE,'matrix_archive_sha256':MATRIX,'archived_r3_mode':REFERENCE,
             'rom_sha256':ROM,'mask_sha256':MASK,'prg_sha256':PRG,'core_sha256':CORE,'board_sha256':BOARD,
             'guard_sha256':GUARD,'runner_sha256':RUNNER,'bridge_sha_members_verified':base_count,'matrix_sha_members_verified':r3_count},
  'changed_source_roles':[{'member':'stock_405_model_host.cpp','before_sha256':vh0['stock_405_model_host.cpp'],
                           'observed_sha256':vh1['stock_405_model_host.cpp']}],
  'workers':{'unmodified':c0['worker_sha256'],'observer':c1['worker_sha256']},
  'native_response_equivalence':{'counts_by_job':j1,'total_each':sum(j1.values()),'native_close_tick_each':close_tick,
                                 'first_response_tick':z1['dme31_status_observations'][0]['response_tick'],
                                 'last_response_tick':z1['dme31_status_observations'][-1]['response_tick'],
                                 'native_end_marker':z1['native_end'],'byte_parity':equality},
  'observation':{'address':'6002','format':'u8','tick':'virtual CPU model oscillator clocks','count':len(rows),
                 'nonzero':sum(1 for _,_,v in rows if v!=0),'distinct_values':sorted({v for _,_,v in rows}),
                 'PC_counts':{p:sum(1 for _,x,_ in rows if x==p) for p in sorted({p for _,p,_ in rows})},
                 'first_two':rows[:2],'first_nonzero':next((x for x in rows if x[-1]),None),'last':rows[-1] if rows else None,
                 'stopped_by_native_close':True,'sentinel_6002_verified':True,'filter':'read_side_callback_of_real_simulated_bus_writes_only',
                 'scope_boundary':'Board58 does not decode byte at 6002; no physical idle valve, PWM, width, position or real units asserted.'},
  'profile_rejections':pts,'sidecar_fail_closed_checks':ntests,
  'file_sha256':{n:S((export/n).read_bytes()) for n in ['observer_6002.patch','fresh_6002.csv','native_6002.log']}}
 put(export/'receipt.json',LOCAL_JSON(receipt))
 print(json.dumps({'status':receipt['status'],'count':len(rows),'values':receipt['observation']['distinct_values'],
                   'first_two':rows[:2],'first_nonzero':receipt['observation']['first_nonzero'],
                   'native_close_tick':close_tick,'archived_r3_parity':all(x['matches_published_r3_same_mode'] for x in equality.values()),
                   'output_csv_sha256':receipt['file_sha256']['fresh_6002.csv'],'new_dir':str(root)}),flush=True)
if __name__=='__main__':main()

