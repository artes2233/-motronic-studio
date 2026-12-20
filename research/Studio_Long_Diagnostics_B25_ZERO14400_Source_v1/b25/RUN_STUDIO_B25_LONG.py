#!/usr/bin/env python3
"""One local Studio invocation of the approved standalone stock B25 VM profile."""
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
ORIGIN="NEW_GUARDED_VIRTUAL_B25_LONG"
PROFILE="VIRTUAL_DME31_60S"
ROUTE="/api/m31-virtual-b25-long/start"
PAGE="a69476eb099ea2e6bb9ddfcd7f64057cb3aefec4de8693d0c72f8a4a59f14325"
ROM="57302f5be00760fae50a1a4e033a19ba7206b0709201f44d5e21f086f4536822"
MASK="5923ed1baf97bf52dcd9b01f62e9414239412af846ad310ae63c539a473e61b8"
WORKER="cba35d9cbe7ae87d686397815f78d33aae613e3d14ff29add741e5bde39989c7"
FIXTURE="d7c3e1e6049645183aac4d3e9e40ca9bfe152673250e87c00c190ffc81315e5d"
REG="5c19ada97085d40a8f7c06a88fec3a4dad1cf15003de2ffe2a9627cedf3318e1"
GUARD="32fe6322fa9334ad9fe117cab1f721e75191071da6f940bd2184fd3ff50b0db3"
SOURCE="982f58ec9521581c1c0721b0af1cc8267af83a7a3a10832aebf193a6fc699f18"
MATRIX="b23f7b7919959330cc9d405a494cbde6deb833bc4cdbed1756d0b7a12882528a"
OLD_PROBE="ff044c29aae84bf2bed726ec0eff1185"
OLD_LONG="eeebfc13af494731a899fc54e0c40873"
CHA=("STATUS_MOTORDREHZAHL","STATUS_MOTORTEMPERATUR")
NAMES=("AF_INET","AF_INET6","AF_UNIX","socketpair")
HOSTENV={"PATH":"/usr/bin:/bin","LC_ALL":"C","PYTHONDONTWRITEBYTECODE":"1"}
SOURCES={
 "run_registered_long_b25.py":"a038a162186a584a85e27669e8881bb49a21e5a188e103fc3e647bda651f7a83",
 "readable_b25_controller.py":"632584ca6f6817577e9ee2572bca531baf056907203d5eec8d080347d601a618",
 "native_long_worker_tail.cpp":"5a6de4c2b8ae23d717f21825c214f31a25794f56a8033b28f44ee120bfb6c5aa"}
PROBE_SOURCE={
 "Fresh_Profile_Receipt.json":"ca99bac3a2b7fbe26fe363704e611eac8f2e4e173975ca16f1d8e67a75069db2",
 "native_primary.log":"a20e2da46349c48286416198f6526ab8df138b76baa4e06843787a1b0b0f445c",
 "capture/stdout.log":"f1c931eccdff7c62baec00b7ee5347b490eebf5b66556a081d7f97d6c430a6a4"}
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
  elif kind=="B25_PROFILE_REGISTERED_AND_ISOLATED_BUILD_COMPLETE":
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
  self.a=a;self.claimed=False;self.lock=Lock();self.page=read(HERE/"START_RU.html",PAGE).decode("utf-8")
  must(self.page.count("M31_LONG_SOURCE_LITERAL")==1 and self.page.count("NAME_LOCAL_TOKEN_VALUE")==1,"VALID_PINNED_UI_MARKERS")
  self.pins()
 def pins(self):
  a=self.a
  for name,pin in SOURCES.items():read(a.profile_sources/name,pin)
  for name,pin in PROBE_SOURCE.items():read(a.cadence_evidence/name,pin)
  must(len(read(a.project/"stock25/b25/7951.bin",ROM,limit=32768))==32768,"EXACT_B25_SIZE")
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
  args=["/usr/bin/python3","-I","-B",str(runtime/"run_registered_long_b25.py"),"long",
        "--workspace",str(a.project),"--sealed-source",str(a.sealed_reference),
        "--probe",str(a.cadence_evidence),"--out",str(d)]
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

class Local(ThreadingHTTPServer):
 daemon_threads=False
 def get_request(self):
  s,p=super().get_request();s.settimeout(5);return s,p

class Handler(BaseHTTPRequestHandler):
 server_version="StudioLongB25Virtual"
 sys_version=""
 def log_message(self,*args):pass
 def one(self,k):
  values=self.headers.get_all(k,[]);return values[0] if len(values)==1 else None
 def headers_common(self,code,mime,size=None,csp="default-src 'none'"):
  self.send_response(code);self.send_header("Content-Type",mime);self.send_header("Cache-Control","no-store")
  self.send_header("X-Content-Type-Options","nosniff");self.send_header("Referrer-Policy","no-referrer")
  self.send_header("Cross-Origin-Resource-Policy","same-origin");self.send_header("Content-Security-Policy",csp)
  self.send_header("X-M31-Diagnostic-Source",ORIGIN);self.send_header("Connection","close")
  if size is not None:self.send_header("Content-Length",str(size))
  self.end_headers();self.close_connection=True
 def bad(self,status,reason):
  data=j({"error":reason});self.headers_common(status,"application/json; charset=utf-8",len(data));self.wfile.write(data)
 def local(self):return self.client_address[0]=="127.0.0.1" and self.one("Host")==self.server.localhost
 def do_GET(self):
  if not self.local():return self.bad(403,"LOOPBACK_ONLY")
  if self.path!="/":return self.bad(404,"ONLY_STUDIO_ENTRY")
  nonce=secrets.token_urlsafe(24)
  bits=re.sub(r"<script(?=[ >])",'<script nonce="'+nonce+'"',self.server.station.page)
  bits=bits.replace("NAME_LOCAL_TOKEN_VALUE",self.server.token).replace("M31_LONG_SOURCE_LITERAL","M31_EXACT_B25_LONG_ONLY")
  b=bits.encode("utf-8")
  self.headers_common(200,"text/html; charset=utf-8",len(b),"default-src 'none'; script-src 'nonce-"+nonce+
     "'; style-src 'unsafe-inline'; connect-src 'self'; img-src data:; form-action 'none'; frame-ancestors 'none'; base-uri 'none'")
  self.wfile.write(b)
 def do_POST(self):
  tok=self.one("X-Bench-Token")
  if not self.local() or self.one("Origin")!="http://"+self.server.localhost or not isinstance(tok,str) or not tok.isascii() or not compare_digest(tok,self.server.token):
   return self.bad(403,"ONLY_CURRENT_LOOPBACK_ORIGIN")
  if self.path!=ROUTE:return self.bad(404,"NO_OTHER_RUNTIME_ROUTE")
  size=self.one("Content-Length")
  if self.one("Content-Type")!="application/json" or self.headers.get_all("Transfer-Encoding") or size is None or not re.fullmatch(r"[1-9][0-9]?",size):
   return self.bad(400,"INVALID_PROFILE_INPUT")
  def once(pairs):
   x=dict(pairs)
   if len(x)!=len(pairs):raise ValueError("DUPLICATE_MEMBER")
   return x
  try:
   decode_profile=self.rfile.read(int(size)).decode("utf-8")
   ask=json.loads(decode_profile,object_pairs_hook=once)
  except (OSError,ValueError,UnicodeError):return self.bad(400,"INVALID_PROFILE_INPUT")
  if ask!={"profile":PROFILE}:return self.bad(400,"ONLY_EXACT_B25_LONG")
  station=self.server.station
  if not station.claim():return self.bad(409,"ONE_INVOCATION_PER_LOCAL_LAUNCH")
  i=secrets.token_hex(16)
  self.headers_common(200,"application/x-ndjson; charset=utf-8")
  broken=False
  def send(event):
   nonlocal broken
   if broken:return False
   try:self.wfile.write(j(event));self.wfile.flush();return True
   except (OSError,TimeoutError):broken=True;return False
  try:station.run(i,send)
  except (OSError,ValueError,KeyError,TypeError,IndexError,subprocess.SubprocessError) as e:
   print(j({"state":"NOT_ACCEPTED","invocation_id":i,"stage":str(e)[:140],"no_retry":True}).decode(),end="",flush=True)
   send({**SCOPES,"invocation_id":i,"state":"UNKNOWN","fresh_data":False})

def qt():
 p=ArgumentParser(description=__doc__)
 for key in ("profile-sources","cadence-evidence","project","sealed-reference","evidence"):
  p.add_argument("--"+key,type=Path,required=True)
 a=p.parse_args()
 for key in ("profile_sources","cadence_evidence","project","sealed_reference"):
  setattr(a,key,getattr(a,key).resolve(strict=True))
 a.evidence=a.evidence.resolve()
 station=Station(a)
 a.evidence.mkdir(mode=0o700);(a.evidence/"invocations").mkdir(mode=0o700)
 with Local(("127.0.0.1",0),Handler) as server:
  server.token=secrets.token_urlsafe(32);server.localhost="127.0.0.1:"+str(server.server_port);server.station=station
  print(j({"listen":"http://"+server.localhost+"/","page_sha256":PAGE,"scope":PROFILE,"guest_started":False}).decode(),end="",flush=True)
  server.serve_forever(poll_interval=.1)
if __name__=="__main__":qt()
