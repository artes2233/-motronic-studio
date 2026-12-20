#!/usr/bin/env python3
"""Register and execute one isolated B25-only VIRTUAL_DME31_60S profile phase."""
from argparse import ArgumentParser
from hashlib import sha256
from pathlib import Path
from zipfile import ZipFile
import json,os,re,runpy,subprocess,sys,time,uuid

ROOT=Path(__file__).resolve().parent
ROM="57302f5be00760fae50a1a4e033a19ba7206b0709201f44d5e21f086f4536822"
MASK="5923ed1baf97bf52dcd9b01f62e9414239412af846ad310ae63c539a473e61b8"
MATRIX="b23f7b7919959330cc9d405a494cbde6deb833bc4cdbed1756d0b7a12882528a"
SOURCE="982f58ec9521581c1c0721b0af1cc8267af83a7a3a10832aebf193a6fc699f18"
GUARD="32fe6322fa9334ad9fe117cab1f721e75191071da6f940bd2184fd3ff50b0db3"
SEAL_SCRIPT="736925bc619e209ac3ddd20616b82602568e138fa2ef98ca529539f4c5982896"
CORE="9b187a44bfdc9a9ef85ead280b9c55b713756470071bd056a277cbcff9e7c963"
BOARD="43dccd6ef6a438e6463002542cb2c17f35a0d325111331a8c3b0534151f07a9b"
OVERRIDES={"CADENCE_PROBE":(4,140000000),"VIRTUAL_DME31_60S":(96,640000000)}
PROFILES={"probe":"CADENCE_PROBE","long":"VIRTUAL_DME31_60S"}
HOSTENV={"PATH":"/usr/bin:/bin","LC_ALL":"C","PYTHONDONTWRITEBYTECODE":"1"}
def need(x,why):
 if not x:raise ValueError(why)
def h(b):return sha256(b).hexdigest()
def J(x):return (json.dumps(x,sort_keys=True,ensure_ascii=False,allow_nan=False,indent=2)+"\n").encode()
def take(p,hx,cap=3<<20):
 need(p.is_file() and not p.is_symlink() and 0<p.stat().st_size<=cap,"SOURCE_SIZE:"+p.name)
 d=p.read_bytes();need(h(d)==hx,"SOURCE_PIN:"+p.name);return d
def put(p,d,mode=0o400):
 with p.open("xb") as f:f.write(d)
 p.chmod(mode)
def log(x):print(json.dumps(x,ensure_ascii=False,sort_keys=True),flush=True)
def inputs(repo,src,phase):
 rom=take(repo/"stock25/b25/7951.bin",ROM);need(len(rom)==32768,"EXACT_STOCK_SIZE")
 take(src,SOURCE)
 with ZipFile(src) as z:
  index=z.namelist();need(z.testzip() is None and len(index)==len(set(index)),"TRUSTED_SOURCE_CRC")
  m={x.split(maxsplit=1)[1]:x.split(maxsplit=1)[0] for x in z.read("SHA256SUMS.txt").decode().splitlines()}
  need(set(m)==set(index)-{"SHA256SUMS.txt"} and all(h(z.read(n))==v for n,v in m.items()),"TRUSTED_SOURCE_MEMBERS")
  seal=z.read("late_read_only.py");need(h(seal)==SEAL_SCRIPT,"EXACT_BWRAP_WRAPPER_SOURCE")
  attestor=z.read("attest.py")
  ref=z.read("reviewed_worker.cpp").decode()
  need(h(ref.encode())=="310f70a410221ac1e85f99863751246ea4eaf622f34eeb5e2c1ac9d65772da9f","REVIEWED_BOOT_AND_OBSERVER_SOURCE")
  original=json.loads(z.read("sealed_fixture.json"))
  need(original["wake_schedule"][1]==[80068182,0] and len(original["wake_schedule"])==11,"EXACT_B25_WAKE_FIXTURE")
 base=repo/"Motronic_405_Workbench_Engine_Mode_Matrix_v1.zip";take(base,MATRIX)
 names=("mask.bin","guard_offline.py","core58.inc","board.inc","DME31.prg","normal_dme31.json","dme31.py","prg_named_scale.py")
 with ZipFile(base) as z:
  need(z.testzip() is None and len(z.namelist())==len(set(z.namelist())),"TRUSTED_WORKBENCH_CRC")
  d={k:z.read("tools/r3/"+k) for k in names}
 need({k:h(d[k]) for k in ("mask.bin","guard_offline.py","core58.inc","board.inc")}==
      {"mask.bin":MASK,"guard_offline.py":GUARD,"core58.inc":CORE,"board.inc":BOARD},"UNCHANGED_CORE_BOARD_MASK_GUARD")
 count,upper=OVERRIDES[phase]
 cutoff=ref.index("struct WX{")
 adc=ref[ref.index("static constexpr array<unsigned,8> initial_adc"):ref.index("static constexpr array<PS,2> plant_ledger")]
 slots=[[t,rpm,a] for t,rpm,half,a in original["plant_schedule"]]
 if phase=="VIRTUAL_DME31_60S":
  slots += [[260000000,880000,[111,0,821,115,728,212]],[420000000,823462,[111,0,821,115,728,240]]]
 led="static constexpr array<PS,"+str(len(slots))+"> plant_ledger={{"+",".join(
  "{"+str(t)+","+str(rpm)+",{"+",".join(map(str,raw))+"}}" for t,rpm,raw in slots)+"}};\n"
 native=(f"#define PLAN_READS {count}\n#include <cctype>\n"+ref[:cutoff]+adc+led).encode()+ (ROOT/"native_long_worker_tail.cpp").read_bytes()
 client=(ROOT/"readable_b25_controller.py").read_bytes()
 plan={"schema":"m31.B25.vetted_long_read_only_vm_spec.v1","mode":phase,"rom_sha256":ROM,"mask_sha256":MASK,
  "reads":count,"first_timeout":19000000,"inter_timeout":600000,"period":5200000,"absolute_model_horizon":upper,
  "minimum_ID_to_CLOSE_ticks":480000000 if phase=="VIRTUAL_DME31_60S" else 0,
  "origin":"one observed successful ID; no reopen; no clock padding after CLOSE",
  "allowed_high_level_jobs":["FACTORY_ID","STATUS_MOTORDREHZAHL","STATUS_MOTORTEMPERATUR","STANDARD_CLOSE"],
  "profile_max":127,"native_transport_per_octet_delay":3200,
  "plateau_inputs":slots,"plant_count":len(slots),"input_not_a_rom_change":True,
  "backend_source_sha256":h(native),"named_client_source_sha256":h(client),"guard_original_sha256":GUARD,
  "transport_is_private_guarded_pipe_only":True,"no_external_interface_or_generic_jobs":True}
 return d,rom,attestor,seal,native,client,plan

def validate_prereq(path,named_client_sha):
 j=json.loads((path/"Fresh_Profile_Receipt.json").read_bytes())
 need(j["result"]=="PASS" and j["profile"]=="CADENCE_PROBE" and j["rom_sha256"]==ROM and j["mask_sha256"]==MASK and
      j["named_client_source_sha256"]==named_client_sha and j["model_period"]==5200000 and
      j["raw_trace_sha256"]==h((path/"native_primary.log").read_bytes()) and
      j["native_stdout_sha256"]==h((path/"capture/stdout.log").read_bytes()) and
      j["observations"]==4 and j["tokens_RES resets and watchdog"]==[0,0],"NEW_EXACT_CADENCE_PROBE_FIRST")
 return j["run_id"]

def start(stage,repo,src,phase,probe):
 d,rom,att,seal,native,client,plan=inputs(repo,src,phase)
 prev=None if phase=="CADENCE_PROBE" else validate_prereq(probe,plan["named_client_source_sha256"])
 if phase!="CADENCE_PROBE":plan["prior_cadence_probe_run_id"]=prev
 need(subprocess.check_output(["/usr/bin/g++","-dumpfullversion"],env=HOSTENV,timeout=5).strip()==b"14.2.0","REVIEWED_ISOLATED_COMPILER_REQUIRED")
 stage.mkdir(mode=0o700)
 put(stage/"late_read_only.py",seal);put(stage/"attest.py",att)
 # Use the already qualified wrapper unmodified. This module constructs a separate case,
 # never alters old source directories or their exact guards.
 mod=runpy.run_path(str(stage/"late_read_only.py"),run_name="approved_wrapper_only")
 worker=mod["build_case"](d,native,plan)
 record=json.loads((stage/"build_receipt.json").read_bytes())
 need(record["same_qualified_guard_sha256"]==GUARD and record["worker_sha256"]==h(worker) and
      record["source_sha256"]==h(native),"PROFILE_BUILD_RECEIPT_PIN")
 case=stage/"case";case.mkdir(mode=0o700)
 files={"late_controller.py":client,"rom.bin":rom,"mask.bin":d["mask.bin"],"worker":worker,
  "model_input.csv":(stage/"sealed_fixture.json").read_bytes(),"attest.py":att,
  **{k:d[k] for k in ("guard_offline.py","dme31.py","prg_named_scale.py","normal_dme31.json","DME31.prg")}}
 standards={k:h(files[k]) for k in ("dme31.py","prg_named_scale.py","normal_dme31.json","DME31.prg","attest.py")}
 files["verified_module_sha.json"]=J(standards)
 for n,x in files.items():put(case/n,x,0o500 if n=="worker" else 0o400)
 registry={"schema":"m31.new_stock_virtual_read_only_profile_registration.v1","profile":phase,
  "registered_in_new_local_sandbox_only":True,"existing_profile_admission_changed":False,
  "entered_read_only_case_sha256":{k:h(v) for k,v in files.items()},"plan":plan,
  "same_guard_environment_and_resource_limits":True}
 put(stage/"Fixed_Profile_Registration.json",J(registry))
 run=uuid.uuid4().hex
 host_ns=json.dumps({k:os.readlink("/proc/self/ns/"+k) for k in ("mnt","pid","ipc","uts")},separators=(",",":"))
 log({"stage":"B25_PROFILE_REGISTERED_AND_ISOLATED_BUILD_COMPLETE","run_id":run,"phase":phase,
  "worker_sha256":h(worker),"profile_sha256":h(files["model_input.csv"]),"vm_not_started_yet":True})
 before=time.time_ns()
 # All controller I/O is within the sandbox. No incoming data from the invoking process.
 rc=mod["launch"](case,stage/"capture",["/usr/bin/python3","-I","-B","/case/late_controller.py",
     run,h(files["model_input.csv"]),h(worker),host_ns])
 raw=(stage/"capture/stdout.log").read_bytes()
 err=(stage/"capture/stderr.log").read_bytes()
 need(all((case/k).read_bytes()==v for k,v in files.items()),"CASE_IMMUTABILITY")
 rows=raw.splitlines()
 primary=b"\n".join(x.split(b",",1)[1] for x in rows if x.startswith(b"PRIMARY,"))+b"\n"
 put(stage/"native_primary.log",primary)
 attested=[json.loads(x.split(b"ISOLATION_JSON,",1)[1]) for x in rows if x.startswith(b"NATIVE_ATTESTATOR,ISOLATION_JSON,")]
 terminal=[json.loads(x.split(b",",1)[1]) for x in rows if x.startswith(b"RESULT,")]
 quality=[json.loads(x.split(b",",1)[1]) for x in rows if x.startswith(b"APP_QUALITY,")]
 observed=(terminal[-1] if terminal else {})
 enough=(rc==0 and observed.get("result")=="PASS" and observed.get("run_id")==run)
 if enough:
  need(len(terminal)==len(attested)==len(quality)==1 and quality[0]["state"]=="NO_FRESH" and
     attested[0]["run_id"]==run and observed["profile"]==phase and observed["B25_only"] is True,"ATTESTED_SAME_FRESH_PROCESS")
  need((stage/"capture/stdout.log").stat().st_mtime_ns>=before,"FRESH_PRIMARY_FILE")
  put(stage/"Native_Sealed_Attestation.json",J(attested[0]))
 out={"result":"PASS" if enough else "NOT_ACCEPTED","profile":phase,"run_id":run,"rom_sha256":ROM,"mask_sha256":MASK,
  "named_client_source_sha256":plan["named_client_source_sha256"],"native_worker_sha256":h(worker),
  "native_tracker_source_sha256":h(native),"model_period":5200000,"observations":len(observed.get("reads",[])),
  "tokens_RES resets and watchdog":[observed.get("source_counters",{}).get(k) for k in ("resets","watchdog")],
  "raw_trace_sha256":h(primary),"native_stdout_sha256":h(raw),"native_stderr_sha256":h(err),"native_exit":rc,
  "prior_cadence_probe":prev,"fresh_profile_registration_sha256":h((stage/"Fixed_Profile_Registration.json").read_bytes()),
  "observed":observed,"scope":"B25 only; separate isolated native fixture; no real K-line, no write, no FAST or arbitrary jobs"}
 if not enough:out["stderr_tail"]=err.decode("utf-8","replace").splitlines()[-6:]
 put(stage/"Fresh_Profile_Receipt.json",J(out))
 log(out)
 return 0 if enough else 2

def main():
 a=ArgumentParser(description=__doc__)
 a.add_argument("phase",choices=tuple(PROFILES));a.add_argument("--workspace",required=True,type=Path)
 a.add_argument("--sealed-source",required=True,type=Path);a.add_argument("--out",required=True,type=Path)
 a.add_argument("--probe",type=Path);o=a.parse_args()
 need((o.phase=="probe" and o.probe is None) or (o.phase=="long" and o.probe and o.probe.is_dir()),"CADENCE_PROBE_PREREQUISITE")
 return start(o.out.resolve(),o.workspace.resolve(),o.sealed_source.resolve(),PROFILES[o.phase],o.probe)
if __name__=="__main__":
 try:sys.exit(main())
 except (OSError,ValueError,KeyError,subprocess.SubprocessError) as e:
  log({"result":"NOT_ACCEPTED","reason":str(e),"no_fallback":True});sys.exit(2)
