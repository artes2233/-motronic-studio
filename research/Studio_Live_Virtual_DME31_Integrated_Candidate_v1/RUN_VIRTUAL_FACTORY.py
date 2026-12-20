#!/usr/bin/env python3
"""App-facing local handler for the already qualified, sealed VM factory read profile."""
from argparse import ArgumentParser
from hashlib import sha256
from hmac import compare_digest
from http.server import BaseHTTPRequestHandler,HTTPServer
import csv
import io
import json
from pathlib import Path
import re
import secrets
import signal
import subprocess
import sys
from zipfile import ZipFile

ROOT=Path(__file__).resolve().parent
SOURCE_ROOT=ROOT/"sealed-source"
POST="/api/m31-virtual-factory/start"
SOURCE="FRESH_ISOLATED_VIRTUAL_FACTORY"
PAGE_SHA='f1644d9acfe2116d1602d32bb872068d4401bb40a98920570b97735c4a2b87d2'
BASE_SHA="55675c67505758a787b93410f42da321336bc126d89dda1bbced74bc39bc10ce"
WORKER="11d6164d0d1b0674a4ec7131b81ea9c1da6a63ab21048fc10cb1b5a7f751deb4"
FIXTURE="8e6e373ad501cf9d3489d56da611cdde9ecd6b4b83f82f6171d079f1ca653cf8"
MASK="5923ed1baf97bf52dcd9b01f62e9414239412af846ad310ae63c539a473e61b8"
SOURCE_FILES={
 "late_read_only.py":"736925bc619e209ac3ddd20616b82602568e138fa2ef98ca529539f4c5982896",
 "late_kernel_fragment.txt":"3842bed4aa22fde888c25d064fb9adfb98e0c1554fa697b048800d040f8a583f",
 "attest.py":"b81a1c6301b60bcfce61d28810e821f3e574c72049b3a763aeb11f2912794c1b",
}
PROJECT_FILES={
 "Motronic_405_Workbench_Engine_Mode_Matrix_v1.zip":"b23f7b7919959330cc9d405a494cbde6deb833bc4cdbed1756d0b7a12882528a",
 "Motronic_405_B25_C4_Sealed_Standard_DME31_Witness_v1.zip":"193270934402e0fb756286337bb7351fecfbb02e49eb53b99fc5e7399933f855",
 "stock25/b25/7951.bin":"57302f5be00760fae50a1a4e033a19ba7206b0709201f44d5e21f086f4536822"
}
EXACT={
 "B25":(None,PROJECT_FILES["stock25/b25/7951.bin"],"a1a48a1a38aa45fabb427ce80258f3af"),
 "ZERO_CAL_14400":("7951_B25_DUAL_KLINE_BOOTWIN_ZERO_CAL.bin","f0ddb26d396827a4e8e8911abcc824057a2149f74b69284499ce6bb1d63f88fb","e74d040f6aa6464586514edc51e24c35"),
 "ZERO_CAL_2400":("7951_B25_DUAL_KLINE_BOOTWIN_ZERO_CAL_2400.bin","e62e9639cb24aa6c75d82a887851bebdf4169a388ce93aae2631c212c6382184","cf63c6e4010148968e9b41c50974c754")
}
FRAMES={"ID":(3,16),"RPM":(23,28),"ECT":(33,38)}
LOCAL_ENV={"PATH":"/usr/bin:/bin","LC_ALL":"C","PYTHONNOUSERSITE":"1","PYTHONDONTWRITEBYTECODE":"1"}

def h(b):return sha256(b).hexdigest()
def pack(o):return json.dumps(o,ensure_ascii=False,allow_nan=False,separators=(",",":")).encode("utf-8")
def need(x,m):
 if not x:raise ValueError(m)
def source_take(p, pin=None, cap=2<<20):
 need(p.is_file() and not p.is_symlink() and p.stat().st_size<=cap,"UNCONFIRMED_LOCAL_INPUT")
 b=p.read_bytes()
 need(pin is None or h(b)==pin,"LOCAL_INPUT_SHA_MISMATCH")
 return b
def jread(p):return json.loads(source_take(p))
def emit(x): print(pack(x).decode(),flush=True)
def write(p,b):
 with p.open("xb") as f:f.write(b)
 p.chmod(0o400)

def preflight():
 for name,pin in SOURCE_FILES.items():source_take(SOURCE_ROOT/name,pin)
 for name,pin in PROJECT_FILES.items():source_take(ROOT/"project"/name,pin)
 for _,(name,pin,_) in EXACT.items():
  if name:
   b=source_take(ROOT/"zero-input"/name,pin)
   need(len(b)==32768,"INPUT_ZERO_SIZE")
 expected=jread(ROOT/"control"/"Published_Build_Receipt.json")
 need(expected["worker_sha256"]==WORKER and expected["fixture_sha256"]==FIXTURE and
      jread(ROOT/"preflight"/"build_receipt.json")==expected and
      h(source_take(ROOT/"preflight"/"build"/"worker",WORKER))==WORKER,"EXACT_COMPILER_PREFLIGHT_REQUIRED")
 return expected

class PairedStation:
 def __init__(self,evidence,build):
  self.evidence=evidence; self.build=build; self.case=None; self.control=None
  self.zero_used=False;self.run_ids=set()
 def invoke(self,phase,invocation):
  if phase=="B25":
   self.control=None;self.zero_used=False
   case=self.evidence/("campaign-"+invocation)
   case.mkdir(mode=0o700)
   for n,pin in SOURCE_FILES.items():write(case/n,source_take(SOURCE_ROOT/n,pin))
   self.case=case
   args=["stock"]
  else:
   need(self.control is not None and not self.zero_used and self.case is not None,"FRESH_CONTROL_REQUIRED")
   self.zero_used=True
   case=self.case
   args=["zeros","--zero-input-dir",str(ROOT/"zero-input")]
  p=subprocess.run([sys.executable,"-I","-B",str(case/"late_read_only.py"),"--workspace",str(ROOT/"project"),*args],
      cwd=case,env=LOCAL_ENV,capture_output=True,stdin=subprocess.DEVNULL,timeout=210,close_fds=True)
  write(case/(phase+"_profile_stdout.jsonl"),p.stdout)
  write(case/(phase+"_profile_stderr.log"),p.stderr)
  if p.returncode!=0:
   why="SEALED_PROFILE_REFUSED"
   try:
    got=json.loads(p.stdout.splitlines()[-1])
    reason=got.get("reason")
    if isinstance(reason,str) and re.fullmatch(r"[A-Z0-9_]{6,100}",reason):why=reason
   except (IndexError,ValueError,AttributeError):pass
   raise ValueError(why)
  need(jread(case/"build_receipt.json")==self.build,"PINNED_NATIVE_WORKER_CHANGED")
  gate=jread(case/"late_B25_gate.json")
  if phase=="B25":
   r=self.ingest(case,"B25")
   need(gate["qualified"] and gate["B25_run_id"]==r["run_id"] and gate["B25_receipt_sha256"]==r["receipt_sha256"] and
        gate["worker_sha256"]==WORKER and gate["fixture_sha256"]==FIXTURE,"NOT_FRESH_EXACT_STOCK_CONTROL")
   self.control=r
   return [r],r["run_id"]
  need(gate["qualified"] and gate["B25_run_id"]==self.control["run_id"] and
       gate["B25_receipt_sha256"]==self.control["receipt_sha256"],"PAIR_LOST_STOCK_GATE")
  after=jread(case/"ZeroCal_Standard_Late_Read_Only_Proof.json")
  need(after["B25"]["run_id"]==self.control["run_id"] and after["authority"]==
       "NATIVE_SOFTWARE_EMULATOR_ONLY_NO_PHYSICAL_K_LINE","PAIR_SOURCE_CONTEXT_MISMATCH")
  result=[]
  for k in ("ZERO_CAL_14400","ZERO_CAL_2400"):
   r=self.ingest(case,k)
   raw=after["candidate"][k]
   need(raw["run_id"]==r["run_id"] and raw["adjudication"]=="PASS_COMMON_TIMING_AND_NATIVE_READS" and
        all(raw[u] is True for u in ("actually_delivered_wake_identical_to_stock",
              "actually_applied_plant_identical_to_stock","same_raw_native_frames_as_B25")),"UNQUALIFIED_ZERO_DIAGNOSTIC")
   result.append(r)
  return result,self.control["run_id"]
 def ingest(self,case,profile):
  d=case/profile
  pin=EXACT[profile][1]
  receipt_data=source_take(d/"receipt.json");r=json.loads(receipt_data)
  native=source_take(d/"stdout.log",r["native_stdout_sha256"])
  isolation=source_take(d/"isolation.json",r["same_process_isolation_sha256"])
  a=json.loads(isolation);w=source_take(d/"virtual_wire.csv")
  run=r["run_id"]
  need(r["profile"]==profile and isinstance(run,str) and re.fullmatch(r"[0-9a-f]{32}",run) and
       run not in self.run_ids and run!=EXACT[profile][2] and r["rom_sha256"]==pin and r["mask_sha256"]==MASK and
       r["worker_sha256"]==WORKER and r["fixture_sha256"]==FIXTURE and r["native_exit"]==0 and
       r["classification"]=="NATIVE_READ_ONLY_CLOSED","NOT_FRESH_EXACT_NATIVE_RESULT")
  need(a["run_id"]==run and a["case"]==profile and a["rom_sha256"]==pin and a["mask_sha256"]==MASK and
       a["native_worker_sha256"]==WORKER and a["input_tape_sha256"]==FIXTURE and
       a["external_client_bytes"]==0 and a["exposed_device_nodes"]==[] and
       a["network_creation_blocked"]=={n:"EPERM" for n in ("AF_INET","AF_INET6","AF_UNIX","socketpair")} and
       a["native_exec"]=="same_process_already_guarded","SAME_PROCESS_ISOLATION_REQUIRED")
  log=list(csv.reader(io.StringIO(native.decode("ascii"))))
  pairs=[tuple(map(int,v[1:])) for v in log if v and v[0]=="WIRE"]
  table=list(csv.reader(io.StringIO(w.decode("ascii"))))
  term=r["terminal"];reads=r["named_native_results"]
  need(log[0]==["BEGIN","0","8320"] and log[-1][:3]==["END","NATIVE_CLOSED",str(term["tick"])] and
       [tuple(map(int,v)) for v in table[1:]]==pairs and len(pairs)==r["native_wire_steps"]==42 and
       term["received"]==term["stops"]==40 and all(term[z]==0 for z in
       ("drops","software_resets","watchdog","hsi_dropped","uart_collision","uart_overrun")),"NOT_A_COMPLETE_NATIVE_RX_SEQUENCE")
  for k,(i,j) in FRAMES.items():
   x=reads[k]
   need(bytes(v[2] for v in pairs[i:j+1]).hex()==x["native_frame_hex"] and
        pairs[j][1]==x["response_complete_model_tick"],"NO_PRIMARY_RX_FOR_DISPLAY_VALUE")
  self.run_ids.add(run)
  return {"profile":profile,"run_id":run,"rom_sha256":pin,"mask_sha256":MASK,"worker_sha256":WORKER,
    "fixture_sha256":FIXTURE,"receipt_sha256":h(receipt_data),"native_stdout_sha256":h(native),
    "virtual_wire_sha256":h(w),"isolation_sha256":h(isolation),"native_exit":0,"terminal":"NATIVE_CLOSED",
    "native_rx_count":len(pairs),"client_delivery_and_stop_count":40,"reset_count":0,"watchdog":0,
    "first_key_tick":r["first_key_tick"],"close_tick":term["tick"],"reads":reads}

class Handler(BaseHTTPRequestHandler):
 server_version="StudioVirtualDiagnostics"
 sys_version=""
 def log_message(self,*_):pass
 def one(self,key):
  x=self.headers.get_all(key,[])
  return x[0] if len(x)==1 else None
 def allowed(self):return self.client_address[0]=="127.0.0.1" and self.one("Host")==self.server.host
 def hdr(self,code,mime,length=None,csp="default-src 'none'"):
  self.send_response(code);self.send_header("Content-Type",mime)
  self.send_header("Connection","close");self.send_header("Cache-Control","no-store")
  self.send_header("X-Content-Type-Options","nosniff")
  self.send_header("Cross-Origin-Resource-Policy","same-origin")
  self.send_header("X-M31-Diagnostic-Source",SOURCE);self.send_header("Content-Security-Policy",csp)
  if length is not None:self.send_header("Content-Length",str(length))
  self.end_headers();self.close_connection=True
 def body(self,status,d):
  encoded=pack(d);self.hdr(status,"application/json; charset=utf-8",len(encoded));self.wfile.write(encoded)
 def do_GET(self):
  if not self.allowed():return self.body(403,{"error":"LOCAL_PAGE_ONLY"})
  if self.path!="/":return self.body(404,{"error":"NOT_FOUND"})
  nonce=secrets.token_urlsafe(24)
  page=self.server.page.replace("<script>",'<script nonce="'+nonce+'">')
  for name in ("fullOnlineRawData","fullOnlineSemanticData"):
   page=page.replace('<script id="'+name+'"','<script nonce="'+nonce+'" id="'+name+'"')
  page=page.replace('NAME_LOCAL_TOKEN_VALUE',self.server.token).replace('M31_DIAG_SOURCE_LITERAL',"M31_EXACT_VIRTUAL_FACTORY_ONLY")
  d=page.encode("utf-8")
  self.hdr(200,"text/html; charset=utf-8",len(d),"default-src 'none'; script-src 'nonce-"+nonce+
      "'; style-src 'unsafe-inline'; connect-src 'self'; form-action 'none'; base-uri 'none'; frame-ancestors 'none'; object-src 'none'")
  self.wfile.write(d)
 def do_POST(self):
  tok=self.one("X-Bench-Token")
  if not self.allowed() or self.one("Origin")!="http://"+self.server.host or tok is None or not tok.isascii() or not compare_digest(tok,self.server.token):
   return self.body(403,{"error":"ONLY_CURRENT_LOCAL_APP"})
  if self.path!=POST:return self.body(404,{"error":"NO_OPERATION_OUTSIDE_VIRTUAL_DIAGNOSTICS"})
  sz=self.one("Content-Length")
  if self.one("Content-Type")!="application/json" or self.headers.get_all("Transfer-Encoding") or sz is None or not re.fullmatch("[0-9]{1,3}",sz) or not 1<=int(sz)<=64:
   return self.body(400,{"error":"INVALID_PHASE_BODY"})
  try:
   cfg=json.loads(self.rfile.read(int(sz)))
   need(type(cfg) is dict and set(cfg)=={"phase"} and cfg["phase"] in ("B25","ZERO"),"INVALID_PHASE")
  except (OSError,ValueError,KeyError,TypeError):return self.body(400,{"error":"INVALID_PHASE"})
  phase=cfg["phase"]; station=self.server.station
  if phase=="ZERO" and (not station.control or station.zero_used):return self.body(409,{"error":"FRESH_B25_REQUIRED"})
  inv=secrets.token_hex(16)
  self.hdr(200,"application/x-ndjson; charset=utf-8")
  base={"invocation_id":inv,"phase":phase,"origin":SOURCE}
  def stream(o):
   self.wfile.write(pack(o)+b"\n");self.wfile.flush()
  stream({**base,"state":"STARTING","fresh_data":False})
  try:
   runs,control=station.invoke(phase,inv)
  except (ValueError,OSError,KeyError,TypeError,subprocess.SubprocessError) as exc:
   emit({**base,"state":"BLOCKED","reason":str(exc)[:160]})
   try:stream({**base,"state":"BLOCKED","notice":"Штатный закрытый профиль не прошёл проверку."})
   except (OSError,TimeoutError):pass
   return
  final={**base,"state":"COMPLETE","fresh_data":False,"control_b25_run_id":control,"runs":runs}
  write(station.evidence/(inv+"_app_response.json"),pack(final)+b"\n");emit(final)
  try:stream(final)
  except (OSError,TimeoutError): pass

class Local(HTTPServer):
 def get_request(self):
  sock,peer=super().get_request(); sock.settimeout(5);return sock,peer

def main():
 a=ArgumentParser(description=__doc__);a.add_argument("--out",type=Path,required=True);opts=a.parse_args()
 evidence=opts.out.resolve();evidence.mkdir(mode=0o700)
 page=source_take(ROOT/"START_RU.html",PAGE_SHA).decode()
 complete=preflight()
 def stop(*_):raise KeyboardInterrupt()
 signal.signal(signal.SIGTERM,stop)
 with Local(("127.0.0.1",0),Handler) as s:
  s.host="127.0.0.1:"+str(s.server_port);s.token=secrets.token_urlsafe(32);s.page=page
  s.station=PairedStation(evidence,complete)
  emit({"state":"READY","origin":"http://"+s.host+"/","source":SOURCE,"startup_no_ecu_run":True,"entry_sha256":PAGE_SHA})
  try:s.serve_forever(poll_interval=.1)
  except KeyboardInterrupt:pass
if __name__=="__main__":main()
