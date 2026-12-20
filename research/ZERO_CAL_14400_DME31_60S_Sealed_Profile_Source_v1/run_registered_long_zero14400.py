#!/usr/bin/env python3
"""Register an independent exact ZERO_CAL_14400 DME31 profile; no B25 or short gate is changed."""
from argparse import ArgumentParser
from hashlib import sha256
from pathlib import Path
from zipfile import ZipFile
import json,os,re,runpy,subprocess,sys,time,uuid

ROOT=Path(__file__).resolve().parent
CASE="ZERO_CAL_14400"
ROM="f0ddb26d396827a4e8e8911abcc824057a2149f74b69284499ce6bb1d63f88fb"
STOCK_ROM="57302f5be00760fae50a1a4e033a19ba7206b0709201f44d5e21f086f4536822"
PILOT="ZERO_CAL_14400_CADENCE_PROBE"
LONG="ZERO_CAL_14400_VIRTUAL_DME31_60S"
SHORT="8960e0c7a8aae05d986f0afa41b15463ab02ec6da9c5fe279dc689d362f13b87"
STOCK_CONTROL="18ebb3c9231e4fafac09034f7a82c4caf2835892937f8be4a9a31e55614fe358"
SHORT_RUN="d45ec48a2e93420293375e751e0edea9"
SHORT_RECEIPT="c6fd97424b89b085aa0aa65abc35f1d84e2f69a8677dfe65d5bc002c04af98b3"
SHORT_FIX="8e6e373ad501cf9d3489d56da611cdde9ecd6b4b83f82f6171d079f1ca653cf8"
STOCK_RUN="eeebfc13af494731a899fc54e0c40873"
APPROVED_PILOT_WORKER="5aafdf98c67d94a0891b837446646457de523fdea1c205dec40698317abc2880"
APPROVED_LONG_WORKER="cba35d9cbe7ae87d686397815f78d33aae613e3d14ff29add741e5bde39989c7"
MASK="5923ed1baf97bf52dcd9b01f62e9414239412af846ad310ae63c539a473e61b8"
MATRIX="b23f7b7919959330cc9d405a494cbde6deb833bc4cdbed1756d0b7a12882528a"
SOURCE="982f58ec9521581c1c0721b0af1cc8267af83a7a3a10832aebf193a6fc699f18"
GUARD="32fe6322fa9334ad9fe117cab1f721e75191071da6f940bd2184fd3ff50b0db3"
SEAL_SCRIPT="736925bc619e209ac3ddd20616b82602568e138fa2ef98ca529539f4c5982896"
CORE="9b187a44bfdc9a9ef85ead280b9c55b713756470071bd056a277cbcff9e7c963"
BOARD="43dccd6ef6a438e6463002542cb2c17f35a0d325111331a8c3b0534151f07a9b"
OVERRIDES={PILOT:(4,140000000),LONG:(96,640000000)}
PROFILES={"probe":PILOT,"long":LONG}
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
def primary_archive(path,pin):
 take(path,pin)
 with ZipFile(path) as z:
  names=z.namelist();need(z.testzip() is None and len(names)==len(set(names)),"REFERENCE_CRC")
  index={line.split(maxsplit=1)[1]:line.split(maxsplit=1)[0] for line in z.read("SHA256SUMS.txt").decode().splitlines()}
  need(set(index)==set(names)-{"SHA256SUMS.txt"} and all(h(z.read(k))==v for k,v in index.items()),"REFERENCE_MEMBERS_PINNED")
  return {n:z.read(n) for n in names}
def lineage(short,stock):
 old=primary_archive(short,SHORT);p="native/ZERO_CAL_14400/"
 rr=old[p+"receipt.json"];r=json.loads(rr);a=json.loads(old[p+"isolation.json"]);term=r["terminal"]
 need(h(rr)==SHORT_RECEIPT and r["run_id"]==a["run_id"]==SHORT_RUN and
      r["rom_sha256"]==a["rom_sha256"]==ROM and r["mask_sha256"]==a["mask_sha256"]==MASK and
      r["profile"]==a["case"]==CASE and r["fixture_sha256"]==SHORT_FIX and
      h(old[p+"stdout.log"])==r["native_stdout_sha256"] and
      h(old[p+"isolation.json"])==r["same_process_isolation_sha256"] and
      r["classification"]=="NATIVE_READ_ONLY_CLOSED" and r["native_exit"]==0 and
      r["native_wire_steps"]==42 and term["queued"]==term["received"]==term["stops"]==40 and
      term["reason"]=="NATIVE_CLOSED" and term["software_resets"]==term["watchdog"]==0,
      "SAME_EXACT_SHORT_ZERO_PRIMARY_REQUIRED")
 st=primary_archive(stock,STOCK_CONTROL);b=json.loads(st["long/Fresh_Profile_Receipt.json"])
 need(b["run_id"]==STOCK_RUN and b["rom_sha256"]==STOCK_ROM and b["mask_sha256"]==MASK and b["result"]=="PASS" and
      b["observations"]==96 and b["native_worker_sha256"]==APPROVED_LONG_WORKER and
      h(st["long/native_primary.log"])==b["raw_trace_sha256"] and
      b["observed"]["ID_to_CLOSE_model_ticks"]==500616612 and
      b["observed"]["fresh_data_after_close"] is False,"EXTERNAL_STOCK_CONTROL_MUST_BE_SEPARATE_AND_COMPLETE")
 return {"short_zero_run_id":SHORT_RUN,"short_zero_evidence_sha256":SHORT,
  "stock_long_run_id":STOCK_RUN,"stock_long_evidence_sha256":STOCK_CONTROL,
  "both_reference_runs_are_archived_not_current":True,"stock_run_does_not_admit_any_zero":True}
def inputs(repo,src,phase,rom_path,short,stock):
 rom=take(rom_path,ROM);need(len(rom)==32768,"EXACT_ZERO14400_IMAGE_SIZE")
 history=lineage(short,stock)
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
  need(h(z.read("sealed_fixture.json"))==SHORT_FIX and original["wake_schedule"][1]==[80068182,0] and
       len(original["wake_schedule"])==11,"EXACT_COMPATIBLE_LATE_WAKE_FIXTURE")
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
 if phase==LONG:
  slots += [[260000000,880000,[111,0,821,115,728,212]],[420000000,823462,[111,0,821,115,728,240]]]
 led="static constexpr array<PS,"+str(len(slots))+"> plant_ledger={{"+",".join(
  "{"+str(t)+","+str(rpm)+",{"+",".join(map(str,raw))+"}}" for t,rpm,raw in slots)+"}};\n"
 native=(f"#define PLAN_READS {count}\n#include <cctype>\n"+ref[:cutoff]+adc+led).encode()+ (ROOT/"native_long_worker_tail.cpp").read_bytes()
 client=(ROOT/"readable_zero14400_controller.py").read_bytes()
 plan={"schema":"m31.zero14400.vetted_long_read_only_vm_spec.v1","mode":phase,"registered_case":CASE,"rom_sha256":ROM,"mask_sha256":MASK,
  "historical_reference":history,
  "reads":count,"first_timeout":19000000,"inter_timeout":600000,"period":5200000,"absolute_model_horizon":upper,
  "minimum_ID_to_CLOSE_ticks":480000000 if phase==LONG else 0,
  "origin":"one observed successful ID; no reopen; no clock padding after CLOSE",
  "allowed_high_level_jobs":["FACTORY_ID","STATUS_MOTORDREHZAHL","STATUS_MOTORTEMPERATUR","STANDARD_CLOSE"],
  "profile_max":127,"native_transport_per_octet_delay":3200,
  "plateau_inputs":slots,"plant_count":len(slots),"input_not_a_rom_change":True,
  "backend_source_sha256":h(native),"named_client_source_sha256":h(client),"guard_original_sha256":GUARD,
  "transport_is_private_guarded_pipe_only":True,"no_external_interface_or_generic_jobs":True}
 return d,rom,attestor,seal,native,client,plan

def validate_prereq(path,named_client_sha):
 j=json.loads((path/"Fresh_Profile_Receipt.json").read_bytes())
 need(j["result"]=="PASS" and j["profile"]==PILOT and j["registered_case"]==CASE and j["native_worker_sha256"]==APPROVED_PILOT_WORKER and j["rom_sha256"]==ROM and j["mask_sha256"]==MASK and
      j["named_client_source_sha256"]==named_client_sha and j["model_period"]==5200000 and
      j["raw_trace_sha256"]==h((path/"native_primary.log").read_bytes()) and
      j["native_stdout_sha256"]==h((path/"capture/stdout.log").read_bytes()) and
      j["observations"]==4 and j["native_exit"]==0 and j["tokens_RES resets and watchdog"]==[0,0] and
      j["observed"]["exact_zero14400_only"] is True and j["observed"]["fresh_data_after_close"] is False,
      "NEW_SAME_EXACT_ZERO_CADENCE_PROBE_FIRST")
 a=json.loads((path/"Native_Sealed_Attestation.json").read_bytes())
 need(a["run_id"]==j["run_id"] and a["case"]==CASE and a["rom_sha256"]==ROM and a["mask_sha256"]==MASK and
      a["native_worker_sha256"]==APPROVED_PILOT_WORKER and
      a["network_creation_blocked"]=={k:"EPERM" for k in ("AF_INET","AF_INET6","AF_UNIX","socketpair")} and
      a["native_exec"]=="same_process_already_guarded" and a["exposed_device_nodes"]==[],"PILOT_SAME_PROFILE_ISOLATION")
 return j["run_id"]

def start(stage,repo,src,phase,probe,rom_path,short,stock):
 d,rom,att,seal,native,client,plan=inputs(repo,src,phase,rom_path,short,stock)
 prev=None if phase==PILOT else validate_prereq(probe,plan["named_client_source_sha256"])
 if phase!=PILOT:plan["prior_cadence_probe_run_id"]=prev
 need(subprocess.check_output(["/usr/bin/g++","-dumpfullversion"],env=HOSTENV,timeout=5).strip()==b"14.2.0","REVIEWED_ISOLATED_COMPILER_REQUIRED")
 stage.mkdir(mode=0o700)
 put(stage/"late_read_only.py",seal);put(stage/"attest.py",att)
 # Use the already qualified wrapper unmodified. This module constructs a separate case,
 # never alters old source directories or their exact guards.
 mod=runpy.run_path(str(stage/"late_read_only.py"),run_name="approved_wrapper_only")
 worker=mod["build_case"](d,native,plan)
 record=json.loads((stage/"build_receipt.json").read_bytes())
 need(record["same_qualified_guard_sha256"]==GUARD and
      record["worker_sha256"]==h(worker)==(APPROVED_PILOT_WORKER if phase==PILOT else APPROVED_LONG_WORKER) and
      record["source_sha256"]==h(native),"PROFILE_BUILD_RECEIPT_PIN")
 case=stage/"case";case.mkdir(mode=0o700)
 files={"late_controller.py":client,"rom.bin":rom,"mask.bin":d["mask.bin"],"worker":worker,
  "model_input.csv":(stage/"sealed_fixture.json").read_bytes(),"attest.py":att,
  **{k:d[k] for k in ("guard_offline.py","dme31.py","prg_named_scale.py","normal_dme31.json","DME31.prg")}}
 standards={k:h(files[k]) for k in ("dme31.py","prg_named_scale.py","normal_dme31.json","DME31.prg","attest.py")}
 files["verified_module_sha.json"]=J(standards)
 for n,x in files.items():put(case/n,x,0o500 if n=="worker" else 0o400)
 registry={"schema":"m31.independent_zero14400_virtual_read_only_registration.v1","profile":phase,"registered_case":CASE,
  "registered_in_new_local_sandbox_only":True,"existing_profile_admission_changed":False,
  "entered_read_only_case_sha256":{k:h(v) for k,v in files.items()},"plan":plan,
  "same_guard_environment_and_resource_limits":True}
 put(stage/"Fixed_Profile_Registration.json",J(registry))
 run=uuid.uuid4().hex
 host_ns=json.dumps({k:os.readlink("/proc/self/ns/"+k) for k in ("mnt","pid","ipc","uts")},separators=(",",":"))
 log({"stage":"ZERO14400_PROFILE_REGISTERED_AND_ISOLATED_BUILD_COMPLETE","run_id":run,"phase":phase,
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
     attested[0]["run_id"]==run and attested[0]["case"]==CASE and attested[0]["rom_sha256"]==ROM and
     observed["profile"]==phase and observed["registered_case"]==CASE and observed["exact_zero14400_only"] is True,"ATTESTED_SAME_FRESH_PROCESS")
  need((stage/"capture/stdout.log").stat().st_mtime_ns>=before,"FRESH_PRIMARY_FILE")
  put(stage/"Native_Sealed_Attestation.json",J(attested[0]))
 out={"result":"PASS" if enough else "NOT_ACCEPTED","profile":phase,"registered_case":CASE,"run_id":run,"rom_sha256":ROM,"mask_sha256":MASK,
  "named_client_source_sha256":plan["named_client_source_sha256"],"native_worker_sha256":h(worker),
  "native_tracker_source_sha256":h(native),"model_period":5200000,"observations":len(observed.get("reads",[])),
  "tokens_RES resets and watchdog":[observed.get("source_counters",{}).get(k) for k in ("resets","watchdog")],
  "raw_trace_sha256":h(primary),"native_stdout_sha256":h(raw),"native_stderr_sha256":h(err),"native_exit":rc,
  "prior_cadence_probe":prev,"fresh_profile_registration_sha256":h((stage/"Fixed_Profile_Registration.json").read_bytes()),
  "observed":observed,"scope":"ZERO_CAL_14400 only; own separate isolated fixture; no real K-line, no write, no FAST or arbitrary jobs"}
 if not enough:out["stderr_tail"]=err.decode("utf-8","replace").splitlines()[-6:]
 put(stage/"Fresh_Profile_Receipt.json",J(out))
 log(out)
 return 0 if enough else 2

def main():
 a=ArgumentParser(description=__doc__)
 a.add_argument("phase",choices=("preflight",*PROFILES));a.add_argument("--workspace",required=True,type=Path)
 a.add_argument("--sealed-source",required=True,type=Path);a.add_argument("--out",type=Path)
 a.add_argument("--rom",required=True,type=Path);a.add_argument("--short-evidence",required=True,type=Path)
 a.add_argument("--prior-stock-long",required=True,type=Path)
 a.add_argument("--probe",type=Path);o=a.parse_args()
 files=(o.rom.resolve(strict=True),o.short_evidence.resolve(strict=True),o.prior_stock_long.resolve(strict=True))
 if o.phase=="preflight":
  need(o.probe is None and o.out is None,"PREFLIGHT_HAS_NO_GUEST_OUTPUT")
  _,_,_,_,_,_,p=inputs(o.workspace.resolve(),o.sealed_source.resolve(),PILOT,*files)
  log({"scope":CASE,"status":"INPUTS_PINNED_PILOT_REQUIRED","guest_started":False,"plan":p})
  return 0
 need(o.out and ((o.phase=="probe" and o.probe is None) or (o.phase=="long" and o.probe and o.probe.is_dir())),"CADENCE_PROBE_PREREQUISITE")
 return start(o.out.resolve(),o.workspace.resolve(),o.sealed_source.resolve(),PROFILES[o.phase],o.probe,*files)
if __name__=="__main__":
 try:sys.exit(main())
 except (OSError,ValueError,KeyError,subprocess.SubprocessError) as e:
  log({"result":"NOT_ACCEPTED","reason":str(e),"no_fallback":True});sys.exit(2)
