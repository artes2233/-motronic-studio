#!/usr/bin/env python3
"""Exactly one local Studio invocation of the independently qualified exact ZERO CAL 14400 VM profile."""
from argparse import ArgumentParser
from hashlib import sha256
from hmac import compare_digest
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from threading import Lock
import json
import os
import re
import secrets
import signal
import subprocess
import time

HERE=Path(__file__).resolve().parent
ORIGIN="NEW_GUARDED_VIRTUAL_ZERO_CAL_14400_LONG"
PROFILE="ZERO_CAL_14400_VIRTUAL_DME31_60S"
CASE="ZERO_CAL_14400"
SHORT_REF="8960e0c7a8aae05d986f0afa41b15463ab02ec6da9c5fe279dc689d362f13b87"
STOCK_LONG_REF="18ebb3c9231e4fafac09034f7a82c4caf2835892937f8be4a9a31e55614fe358"
ROUTE="/api/m31-virtual-zero14400-long/start"
ROM="f0ddb26d396827a4e8e8911abcc824057a2149f74b69284499ce6bb1d63f88fb"
MASK="5923ed1baf97bf52dcd9b01f62e9414239412af846ad310ae63c539a473e61b8"
WORKER="cba35d9cbe7ae87d686397815f78d33aae613e3d14ff29add741e5bde39989c7"
FIXTURE="b13c9b2c2797ff25563c7861138b24a92aeb7ea0533d040117d2e7e15fccb3b2"
REG="ca82302f769c1aa5279fda57056807d87a308f4553350996a74662d11a091825"
GUARD="32fe6322fa9334ad9fe117cab1f721e75191071da6f940bd2184fd3ff50b0db3"
SOURCE="982f58ec9521581c1c0721b0af1cc8267af83a7a3a10832aebf193a6fc699f18"
MATRIX="b23f7b7919959330cc9d405a494cbde6deb833bc4cdbed1756d0b7a12882528a"
OLD_PROBE="752cd5a2e4314f11b39ada37ba592a3c"
OLD_LONG="564eefbeb1d649ac9f04f94155db983c"
CHA=("STATUS_MOTORDREHZAHL","STATUS_MOTORTEMPERATUR")
NAMES=("AF_INET","AF_INET6","AF_UNIX","socketpair")
HOSTENV={"PATH":"/usr/bin:/bin","LC_ALL":"C","PYTHONDONTWRITEBYTECODE":"1"}
SOURCES={'run_registered_long_zero14400.py': 'e50a049782fe1a13589315233c917fa4c5d39cfaea725194e9699ccde4566cf3', 'readable_zero14400_controller.py': '9beb0a23ebd25ce51fbd61e7a7c326c998f34b5d336b468bb2ccb310ccc7fc3f', 'native_long_worker_tail.cpp': '5a6de4c2b8ae23d717f21825c214f31a25794f56a8033b28f44ee120bfb6c5aa'}
PROBE_SOURCE={'Fresh_Profile_Receipt.json': '006e8d93ad98a2fc88c5414f511bcc3e691b8c6f4e4f5b5315f4721ade48a1c0', 'Native_Sealed_Attestation.json': 'd03e14c818938fd91323b45475143d14dc6f2b27f44bb0a2248b18482f752533', 'native_primary.log': '546709fd1ac124d9137b0fc5a83c8212cdbb4dad3a42d51dfe41cfb2a61924c9', 'capture/stdout.log': '2b0086d5a54d45a9d1ed3410437264d3211328017704c3571ad08d1bff364c7b'}
SCOPES={"origin":ORIGIN,"profile":PROFILE,"rom_sha256":ROM,"mask_sha256":MASK,"model_hz":8000000}
CAP=4<<20

def h(b):return sha256(b).hexdigest()
def must(p,label):
 if not p:raise ValueError(label)
def j(x):return json.dumps(x,sort_keys=True,ensure_ascii=False,allow_nan=False,separators=(",",":")).encode("utf-8")+b"\n"
def put(p,b):
 with p.open("xb") as f:f.write(b)
 p.chmod(0o400)
def read(p,pin=None,*,born=None,limit=CAP):
 must(p.is_file() and not p.is_symlink(),"EXPECTED_LOCAL_FILE")
 st=p.stat();must(0<st.st_size<=limit and (born is None or st.st_mtime_ns>=born),"EXPECTED_FRESH_BOUNDED_FILE")
 b=p.read_bytes();must(len(b)<=limit and (pin is None or h(b)==pin),"EXPECTED_EXACT_LOCAL_FILE:"+p.name)
 return b
def decode(b):return json.loads(b)
def num(n):return type(n) is int
def run_id(x):return isinstance(x,str) and re.fullmatch(r"[a-f0-9]{32}",x) is not None

class Tail:
 def __init__(self,p,born):
  self.p=p;self.born=born;self.off=0;self.buf=b""
 def lines(self):
  if not self.p.is_file():return []
  st=self.p.stat()
  must(not self.p.is_symlink() and self.born<=st.st_mtime_ns and self.off<=st.st_size<=CAP,"NOT_ONE_GROWING_FRESH_FILE")
  if st.st_size==self.off:return []
  with self.p.open("rb") as f:
   f.seek(self.off);d=f.read(CAP+1-self.off)
  self.off+=len(d);must(self.off<=CAP,"PRIMARY_LOG_CAP")
  bins=(self.buf+d).split(b"\n");self.buf=bins.pop()
  must(len(self.buf)<=131072 and all(len(x)<=131072 for x in bins),"PRIMARY_LINE_CAP")
  return bins

class Capture:
 def __init__(self):
  self.line=0;self.main=[];self.stores={};self.wire={};self.ops=[];self.rows=[]
  self.id=None;self.end=None;self.quality=None;self.att=None;self.result=None
 def answer(self,pair,tick):
  must(type(pair) is list and len(pair)==2 and all(num(q) for q in pair),"WIRE_INDEX_INVALID")
  lo,hi=pair;must(0<=lo<=hi<len(self.wire) and hi-lo<=15,"WIRE_FRAME_NOT_OBSERVED")
  rows=[self.wire[i] for i in range(lo,hi+1)]
  must(rows[-1][0]==tick and all(a[0]<b[0] for a,b in zip(rows,rows[1:])),"WIRE_TICK_NOT_OBSERVED")
  return bytes(x[1] for x in rows)
 def add(self,line):
  self.line+=1
  tag,cut,data=line.partition(b",")
  must(cut==b",","NATIVE_LINE_FORMAT")
  if tag==b"PRIMARY":
   self.main.append(data)
   k,sep,rest=data.partition(b",");must(sep==b",","PRIMARY_LINE_FORMAT")
   if len(self.main)==1:must(data==b"BEGIN,0,8320,96,640000000","EXACT_ACTIVE_BEGIN")
   if k==b"SBUF_STORE":
    n,t,pc,octet,baud=map(int,rest.split(b","))
    must(n==len(self.stores) and 0<=octet<=255 and pc==0x23e8 and baud==320,"OBSERVED_NATIVE_GUEST_STORE")
    self.stores[n]=(t,octet)
   elif k==b"WIRE":
    n,t,octet=map(int,rest.split(b","));store=self.stores.get(n)
    must(n==len(self.wire) and store is not None and store[1]==octet and 3200<=t-store[0]<=3712,"OBSERVED_STORE_WIRE_PAIR")
    self.wire[n]=(t,octet)
   elif k==b"READ_OPPORTUNITY":
    n,due,at=map(int,rest.split(b","))
    must(self.id is not None and self.end is None and n==len(self.ops) and 0<=at-due<=512 and
         due==self.id["tick_model"]+5200000*(n+1),"ACTIVE_NAMED_OPPORTUNITY")
    self.ops.append((n,due,at))
   elif k==b"END":
    must(self.end is None,"DUPLICATE_NATIVE_END")
    fields=rest.split(b",")
    must(len(fields)==16 and re.fullmatch(rb"[A-Z_]+",fields[0]) is not None,"ACTUAL_END_FIELDS")
    vals=list(map(int,fields[1:]))
    self.end=(fields[0].decode("ascii"),vals)
    return "NATIVE_STOP",{"tick_model":vals[0]}
  elif tag==b"FULL_ID":
   x=decode(data);t=x["tick_model"]
   pkt=self.answer(x["wire_indices"],t)
   must(self.id is None and self.end is None and num(t) and x["id_ascii"]=="5040021620" and x["epoch"]==1 and
        pkt.hex()==x["native_frame_hex"] and len(pkt)==14 and pkt[3:-1]==b"5040021620","NO_PRIMARY_IDENTIFICATION")
   self.id=x
   return "IDENTIFIED",{"tick_model":t,"id_ascii":x["id_ascii"]}
  elif tag==b"LIVE_NAMED_RX":
   x=decode(data);i=len(self.rows);t=x["rx_end_tick"];op=self.ops[i];c=i%2
   pkt=self.answer(x["wire_indices"],t)
   must(self.id is not None and self.end is None and i<96 and len(pkt)==6 and pkt[0]==5 and pkt[-1]==3 and
        x["epoch"]==1 and x["sequence"]==2+2*i and pkt[1]==x["sequence"]+1 and pkt[2]==(251 if c else 254) and
        x["index"]==i and x["phase"]=="FRESH" and x["job"]==CHA[c] and op==(i,x["slot_due_model_tick"],x["slot_native_tick"]) and
        num(t) and t>max(op[-1],self.rows[-1]["rx_end_tick"] if self.rows else self.id["tick_model"]) and
        num(x["raw"]) and (int.from_bytes(pkt[3:5],"big") if c else pkt[3])==x["raw"] and
        x["native_frame_hex"]==pkt.hex() and x["unit"]==("Grad C" if c else "1/min") and
        re.fullmatch(r"-?\d{1,6}(?:\.\d{1,3})?",x["display"]),"NO_PRIMARY_FRESH_VALUE")
   self.rows.append(x)
   return "OBSERVED",{"index":i,"job":x["job"],"tick_model":t,"raw":x["raw"],"value":x["display"],"unit":x["unit"],
                        "primary_source_line_1":self.line}
  elif tag==b"NATIVE_ATTESTATOR":
   prefix=b"ISOLATION_JSON,"
   must(data.startswith(prefix) and self.att is None,"ONE_NATIVE_ATTESTATION")
   self.att=decode(data[len(prefix):])
  elif tag==b"APP_QUALITY":
   must(self.quality is None,"ONE_CONTROLLER_QUALITY");self.quality=decode(data)
  elif tag==b"RESULT":
   must(self.result is None,"ONE_CONTROLLER_RESULT");self.result=decode(data)
  return None

class RunnerOutput:
 def __init__(self):
  self.build=None;self.registered=None;self.terminal=None
 def add(self,line):
  root=decode(line);must(type(root) is dict and self.terminal is None,"RUNNER_OUTPUT_FORMAT")
  kind=root.get("stage")
  if kind=="SEALED_BUILD_READY_NO_GUEST":
   must(self.build is None and self.registered is None and root.get("worker_sha256")==WORKER and
        root.get("fixture_sha256")==FIXTURE and root.get("same_qualified_guard_sha256")==GUARD and
        root.get("schema")=="motronic405.isolated_late_standard_read.tools.v1","EXACT_BUILD_NOTICE")
   self.build=root
  elif kind=="ZERO14400_PROFILE_REGISTERED_AND_ISOLATED_BUILD_COMPLETE":
   rr=root.get("run_id")
   must(self.build is not None and self.registered is None and run_id(rr) and rr not in (OLD_LONG,OLD_PROBE) and
        root.get("phase")==PROFILE and root.get("worker_sha256")==WORKER and root.get("profile_sha256")==FIXTURE and
        root.get("vm_not_started_yet") is True,"NEW_RUN_BINDING")
   self.registered=root;return rr
  else:
   must(kind is None and root.get("result") in ("PASS","NOT_ACCEPTED") and
        (root.get("result")!="PASS" or self.registered is not None and
         root.get("run_id")==self.registered["run_id"]),"EXACT_TERMINAL_NOTICE")
   self.terminal=root
  return None

class Station:
 def __init__(self,a):
  self.a=a;self.claimed=False;self.lock=Lock()
  self.pins()
 def pins(self):
  a=self.a
  for name,pin in SOURCES.items():read(a.profile_sources/name,pin)
  for name,pin in PROBE_SOURCE.items():read(a.cadence_evidence/name,pin)
  must(len(read(a.zero_rom,ROM,limit=32768))==32768,"EXACT_ZERO14400_SIZE")
  read(a.short_evidence,SHORT_REF)
  read(a.stock_long_evidence,STOCK_LONG_REF)
  p=decode(read(a.cadence_evidence/"Fresh_Profile_Receipt.json",PROBE_SOURCE["Fresh_Profile_Receipt.json"]))
  c=decode(read(a.cadence_evidence/"Native_Sealed_Attestation.json",PROBE_SOURCE["Native_Sealed_Attestation.json"]))
  must(p["run_id"]==c["run_id"]==OLD_PROBE and p["registered_case"]==c["case"]==CASE and p["rom_sha256"]==c["rom_sha256"]==ROM and p["result"]=="PASS" and p["observations"]==4,"EXACT_OWN_ZERO_PILOT")
  read(a.project/"Motronic_405_Workbench_Engine_Mode_Matrix_v1.zip",MATRIX)
  read(a.sealed_reference,SOURCE)
 def claim(self):
  with self.lock:
   if self.claimed:return False
   self.claimed=True; return True
 def run(self,inv,send):
  self.pins()
  a=self.a;out=a.evidence/"invocations"/inv;out.mkdir(mode=0o700)
  d=out/"new-native";born=time.time_ns()
  own_pilot=out/"sealed-zero-cadence";own_pilot.mkdir(mode=0o700)
  for name,pin in PROBE_SOURCE.items():
   dpath=own_pilot/name;dpath.parent.mkdir(mode=0o700,parents=True,exist_ok=True)
   put(dpath,read(a.cadence_evidence/name,pin))
  runtime=out/"pinned-profile-sources";runtime.mkdir(mode=0o700)
  for name,pin in SOURCES.items():put(runtime/name,read(a.profile_sources/name,pin))
  base={**SCOPES,"invocation_id":inv}
  capture=Capture();run=None;delivered=0
  audit=out/"Host_Stream_Events.jsonl"
  def rec(event,**info):
   with audit.open("ab") as f:f.write(j({"event":event,"host_time_ns":time.time_ns(),**base,**info}))
  def emit(state,publish=True,**data):
   event={**base,"state":state,"fresh_data":state=="OBSERVED",**data}
   if run is not None:event.update(run_id=run,worker_sha256=WORKER,fixture_sha256=FIXTURE)
   if not publish:return False
   sent=send(event)
   rec("HTTP_EVENT",state=state,run_id=run,flushed=sent,
       **{n:event[n] for n in ("index","tick_model","primary_source_line_1") if n in event})
   return sent
  rec("UI_POST_AUTHORIZED",guest_before_http=False)
  emit("STARTING")
  args=["/usr/bin/python3","-I","-B",str(runtime/"run_registered_long_zero14400.py"),"long",
        "--workspace",str(a.project),"--sealed-source",str(a.sealed_reference),
        "--probe",str(own_pilot),"--out",str(d),"--rom",str(a.zero_rom),
        "--short-evidence",str(a.short_evidence),"--prior-stock-long",str(a.stock_long_evidence)]
  hs=out/"profile_host_stdout.jsonl"
  with hs.open("xb") as so,(out/"profile_host_stderr.log").open("xb") as se:
   job=subprocess.Popen(args,stdin=subprocess.DEVNULL,stdout=so,stderr=se,env=HOSTENV,
               close_fds=True,start_new_session=True,cwd=a.project)
   rec("EXACT_RUNNER_SPAWNED",process_id=job.pid)
   heart=Tail(hs,born);primary=Tail(d/"capture/stdout.log",born)
   deadline=time.monotonic()+88
   runner_output=RunnerOutput()
   try:
    while True:
     for line in heart.lines():
      rr=runner_output.add(line)
      if rr is not None:
       read(d/"Fixed_Profile_Registration.json",REG,born=born,limit=65536)
       run=rr;emit("BOUND")
     waiting=primary.lines()
     # If END has already been written within the buffer, do not imply another
     # observation from that buffer is still current, even if it was valid.
     open_now=job.poll() is None and not any(line.startswith(b"PRIMARY,END,") for line in waiting)
     for line in waiting:
      must(run is not None,"NO_BOUND_RUN_FOR_CAPTURE")
      v=capture.add(line)
      if v is None:continue
      tag,data=v
      if tag=="NATIVE_STOP":
       rec("ACTUAL_NATIVE_END_OBSERVED",run_id=run,end_model_tick=data["tick_model"])
       emit(tag,**data)
      else:
       # ID may be displayed as provenance if its source is present even on
       # a fast host; only actual pre-END samples are emitted as fresh.
       sent=emit(tag,publish=(tag=="IDENTIFIED" or (open_now and capture.end is None)),
                 **data)
       if sent and tag=="OBSERVED":delivered+=1
     if job.poll() is not None and not waiting:
      # Re-check these files after the child exited, to consume the last flush.
      if heart.off<hs.stat().st_size or (
       primary.p.exists() and primary.off<primary.p.stat().st_size):continue
      break
     must(time.monotonic()<deadline,"RUNNER_DEADLINE");time.sleep(.012)
    must(not heart.buf and not primary.buf,"PARTIAL_LOG_LINE")
    result=self.finish(d,born,run,job.returncode,runner_output.terminal,capture)
   finally:
    if job.poll() is None:
     # No protocol retry or new guest. Terminate only this one process group.
     os.killpg(job.pid,signal.SIGKILL);job.wait(timeout=5)
   rec("FINAL_NATIVE_ATTESTATION_AND_PRIMARY_VALIDATED",run_id=run,
       source_frames=len(capture.rows),observations_forwarded_live=delivered)
   put(out/"Final_App_Receipt.json",j({**base,**result,"run_id":run,
       "archive_used_as_runtime":False,"live_records_delivered":delivered,"fresh_data":False}))
   emit("COMPLETE",**result)
 def finish(self,d,born,run,rc,part,c):
  rbytes=read(d/"Fresh_Profile_Receipt.json",born=born);r=decode(rbytes)
  bprimary=read(d/"native_primary.log",r["raw_trace_sha256"],born=born)
  bout=read(d/"capture/stdout.log",r["native_stdout_sha256"],born=born)
  attest=read(d/"Native_Sealed_Attestation.json",born=born);a=decode(attest);o=r["observed"]
  reg=decode(read(d/"Fixed_Profile_Registration.json",REG,born=born));current=reg["entered_read_only_case_sha256"]
  must(rc==0 and r==part and r["result"]=="PASS" and r["native_exit"]==0 and r["profile"]==PROFILE and
       run==r["run_id"]==o["run_id"]==a["run_id"] and r["prior_cadence_probe"]==OLD_PROBE and
       r["registered_case"]==o["registered_case"]==a["case"]==reg["registered_case"]==CASE and o["exact_zero14400_only"] is True and
       all(k["rom_sha256"]==ROM and k["mask_sha256"]==MASK for k in (r,o,a)) and
       r["native_worker_sha256"]==o["worker_sha256"]==a["native_worker_sha256"]==WORKER and
       current["guard_offline.py"]==GUARD and current["worker"]==WORKER and
       not reg["existing_profile_admission_changed"] and reg["same_guard_environment_and_resource_limits"] and
       o["fixture_sha256"]==a["input_tape_sha256"]==FIXTURE,"NO_SAME_EXACT_QUALIFIED_TERMINAL")
  must(c.att==a and a["native_exec"]=="same_process_already_guarded" and a["seccomp_mode"]==2 and
       a["network_creation_blocked"]=={n:"EPERM" for n in NAMES} and
       not a["exposed_device_nodes"] and not a["workspace_visible"] and not a["external_client_bytes"] and
       a["caps_all_zero"] and a["readonly_case_and_usr"] and a["no_new_privs"] and
       a["fds"]==[0,1,2] and all(a["namespaces_separate"].values()) and
       a["resource_limits"]=={"AS":[671088640,671088640],"CORE":[0,0],"CPU":[42,42],"FSIZE":[16777216,16777216]},
       "EXACT_GUEST_ISOLATION_REQUIRED")
  must(c.id is not None and c.result==o and c.quality["run_id"]==run and c.quality["state"]=="NO_FRESH" and
       bprimary==b"\n".join(c.main)+b"\n" and len(c.wire)==len(c.stores)==1076 and
       c.rows==o["reads"] and len(c.rows)==len(c.ops)==96,"PRIMARY_GUEST_RESULT_REQUIRED")
  end,vals=c.end;src=o["source_counters"];idt=c.id["tick_model"];end_t=vals[0]
  must(end=="NATIVE_CLOSED" and c.main[-1].startswith(b"END,NATIVE_CLOSED,") and end_t==o["close_model_tick"] and
       idt==o["full_id_model_tick"] and src["queued"]==src["received"]==src["stops"]==1074 and
       end_t-idt==o["ID_to_CLOSE_model_ticks"] and end_t-idt>=480000000 and vals[-7:]==[0,0,0,0,0,0,1] and
       c.main[-2]==("NATIVE_CLOSE_PC,"+str(end_t)+",9904").encode("ascii") and
       o["fresh_data_after_close"] is False and not any(src[k] for k in ("resets","watchdog","collision","overrun","hsi_drops","drops")) and
       o["samples"]=={CHA[0]:{"distinct_raw":[20,22],"fresh":48},CHA[1]:{"distinct_raw":[212,240],"fresh":48}},
       "INCOMPLETE_NATIVE_SESSION")
  return {"terminal":end,"id_ascii":c.id["id_ascii"],"id_tick":idt,"close_tick":end_t,
          "duration_ticks":end_t-idt,"duration_model_s":(end_t-idt)/8000000,"rpm_count":48,"ect_count":48,
          "reset_count":src["resets"],"watchdog":src["watchdog"],"receipt_sha256":h(rbytes),"native_primary_sha256":h(bprimary),
          "native_stdout_sha256":h(bout),"attestation_sha256":h(attest)}

