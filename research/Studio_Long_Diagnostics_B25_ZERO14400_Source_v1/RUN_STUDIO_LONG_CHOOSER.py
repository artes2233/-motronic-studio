#!/usr/bin/env python3
"""Separate localhost Studio entry for one selected exact read-only VM profile."""
from argparse import ArgumentParser
from hashlib import sha256
from hmac import compare_digest
from http.server import BaseHTTPRequestHandler,ThreadingHTTPServer
from pathlib import Path
from threading import Lock
from types import SimpleNamespace
import json,re,secrets,subprocess

HERE=Path(__file__).resolve().parent
PAGE="4581700aec8803b6cb990479cbc8eb61ee818e3a62aec47e47b5c9e64e8e7040"
ZERO_ADAPTER="234b78ca4eaef505832cada5a4dc42a0a137a080dbd21332e2545c6f0d5ab5bb"
B25_SERVER="6360545053467987eadb75af09dbe120305b10cd1e6e1f52765eed4c134cc21c"
B25_PAGE="a69476eb099ea2e6bb9ddfcd7f64057cb3aefec4de8693d0c72f8a4a59f14325"
B25_ROUTE="/api/m31-virtual-b25-long/start"
ZERO_ROUTE="/api/m31-virtual-zero14400-long/start"
B25_GATE={"profile":"VIRTUAL_DME31_60S"}
ZERO_GATE={"profile":"ZERO_CAL_14400_VIRTUAL_DME31_60S"}
B25_ORIGIN="NEW_GUARDED_VIRTUAL_B25_LONG"
ZERO_ORIGIN="NEW_GUARDED_VIRTUAL_ZERO_CAL_14400_LONG"

def sha(b):return sha256(b).hexdigest()
def j(o):return json.dumps(o,ensure_ascii=False,sort_keys=True,allow_nan=False,separators=(",",":")).encode()+"\n".encode()
def must(x,reason):
 if not x:raise ValueError(reason)
def verify_path(p,pin):
 must(p.is_file() and not p.is_symlink(),"EXPECTED_APPLICATION_SOURCE")
 b=p.read_bytes();must(0<len(b)<4*1024*1024 and sha(b)==pin,"APPLICATION_SOURCE_PIN:"+p.name);return b
def strict_pairs(pairs):
 o=dict(pairs);must(len(o)==len(pairs),"DUPLICATE_JSON_KEY");return o
def choose(route,body):
 if type(body) is not dict:return None
 if route==B25_ROUTE and body==B25_GATE:return "B25"
 if route==ZERO_ROUTE and body==ZERO_GATE:return "ZERO_CAL_14400"
 return None

class HTTP(ThreadingHTTPServer):
 daemon_threads=False
 def get_request(self):
  sock,peer=super().get_request();sock.settimeout(5);return sock,peer
class Handler(BaseHTTPRequestHandler):
 server_version="LocalStudioLongProfileChooser"
 sys_version=""
 def log_message(self,*_):pass
 def one(self,key):
  x=self.headers.get_all(key,[]);return x[0] if len(x)==1 else None
 def local(self):return self.client_address[0]=="127.0.0.1" and self.one("Host")==self.server.localhost
 def allowed(self):
  k=self.one("X-Bench-Token")
  return self.local() and self.one("Origin")=="http://"+self.server.localhost and isinstance(k,str) and k.isascii() and compare_digest(k,self.server.token)
 def headers_common(self,n,mime,size=None,csp="default-src 'none'",source=None):
  self.send_response(n);self.send_header("Content-Type",mime);self.send_header("Cache-Control","no-store")
  self.send_header("X-Content-Type-Options","nosniff");self.send_header("Referrer-Policy","no-referrer")
  self.send_header("Content-Security-Policy",csp);self.send_header("Cross-Origin-Resource-Policy","same-origin")
  self.send_header("Connection","close")
  if size is not None:self.send_header("Content-Length",str(size))
  if source:self.send_header("X-M31-Diagnostic-Source",source)
  self.end_headers();self.close_connection=True
 def bad(self,n,reason):
  b=j({"error":reason});self.headers_common(n,"application/json; charset=utf-8",len(b));self.wfile.write(b)
 def do_GET(self):
  if not self.local():return self.bad(403,"LOOPBACK_ONLY")
  if self.path!="/":return self.bad(404,"ONLY_STUDIO_ENTRY")
  nonce=secrets.token_urlsafe(24)
  html=re.sub(r"<script(?=[ >])",'<script nonce="'+nonce+'"',self.server.page)
  b=html.replace("NAME_LOCAL_TOKEN_VALUE",self.server.token).replace(
   "M31_LONG_SOURCE_LITERAL","M31_EXACT_B25_LONG_ONLY").replace(
   "M31_LONG_ZERO_SOURCE_LITERAL","M31_EXACT_ZERO14400_LONG_ONLY").encode()
  self.headers_common(200,"text/html; charset=utf-8",len(b),"default-src 'none'; script-src 'nonce-"+nonce+
     "'; style-src 'unsafe-inline'; connect-src 'self'; img-src data:; form-action 'none'; frame-ancestors 'none'; base-uri 'none'")
  self.wfile.write(b)
 def do_POST(self):
  if not self.allowed():return self.bad(403,"CURRENT_LOOPBACK_ORIGIN_ONLY")
  if self.path not in (B25_ROUTE,ZERO_ROUTE):return self.bad(404,"NO_OTHER_RUNTIME_ROUTE")
  n=self.one("Content-Length")
  if self.one("Content-Type")!="application/json" or self.headers.get_all("Transfer-Encoding") or not n or not re.fullmatch(r"[1-9][0-9]?",n):
   return self.bad(400,"INVALID_PROFILE_DATA")
  try:cfg=json.loads(self.rfile.read(int(n)),object_pairs_hook=strict_pairs)
  except (ValueError,OSError):return self.bad(400,"INVALID_PROFILE_DATA")
  target=choose(self.path,cfg)
  if not target:return self.bad(400,"BLOCKED_WRONG_CASE_OR_ROUTE")
  with self.server.claim:
   if self.server.claimed:return self.bad(409,"ONE_GUEST_PER_LAUNCH_NO_RETRY")
   self.server.claimed=True
  source,station,scope=self.server.targets[target]
  inv=secrets.token_hex(16)
  self.headers_common(200,"application/x-ndjson; charset=utf-8",source=source)
  broken=False
  def send(event):
   nonlocal broken
   if broken:return False
   try:self.wfile.write(j(event));self.wfile.flush();return True
   except OSError:broken=True;return False
  try:station.run(inv,send)
  except (OSError,ValueError,KeyError,TypeError,IndexError,subprocess.SubprocessError) as e:
   print(j({"target":target,"state":"NOT_ACCEPTED","reason":str(e)[:140],"invocation_id":inv,"no_fallback":True}).decode(),end="",flush=True)
   send({**scope,"invocation_id":inv,"state":"UNKNOWN","fresh_data":False})

def settings(o):
 old=HERE/"b25/RUN_STUDIO_B25_LONG.py";zero=HERE/"zero14400_station.py"
 old_bytes=verify_path(old,B25_SERVER);verify_path(HERE/"b25/START_RU.html",B25_PAGE)
 zero_bytes=verify_path(zero,ZERO_ADAPTER);page=verify_path(HERE/"START_RU.html",PAGE).decode("utf-8")
 keys=("NAME_LOCAL_TOKEN_VALUE","M31_LONG_SOURCE_LITERAL","M31_LONG_ZERO_SOURCE_LITERAL","M31_DIAG_SOURCE_LITERAL")
 must(all(page.count(x)==1 for x in keys),"ONLY_TWO_EXPECTED_DIAGNOSTIC_MODE_MARKERS")
 # Load the already verified contents, never re-read these paths after verification.
 b={"__file__":str(old),"__name__":"exact_unchanged_B25_Studio_Adapter"}
 z={"__file__":str(zero),"__name__":"separate_exact_zero14400_Studio_Adapter"}
 exec(compile(old_bytes,str(old),"exec"),b)
 exec(compile(zero_bytes,str(zero),"exec"),z)
 must(b["ROUTE"]==B25_ROUTE and z["ROUTE"]==ZERO_ROUTE and b["ORIGIN"]==B25_ORIGIN and z["ORIGIN"]==ZERO_ORIGIN and
      b["PROFILE"]==B25_GATE["profile"] and z["PROFILE"]==ZERO_GATE["profile"],"EXACT_DISTINCT_ROUTING")
 common={"project":o.project,"sealed_reference":o.sealed_reference,"evidence":o.evidence}
 ba=SimpleNamespace(**common,profile_sources=o.b25_profile_sources,cadence_evidence=o.b25_cadence_evidence)
 za=SimpleNamespace(**common,profile_sources=o.zero_profile_sources,cadence_evidence=o.zero_cadence_evidence,
    zero_rom=o.zero_rom,short_evidence=o.short_evidence,stock_long_evidence=o.stock_long_evidence)
 bs,zs=b["Station"](ba),z["Station"](za)
 return page,{"B25":(B25_ORIGIN,bs,b["SCOPES"]),"ZERO_CAL_14400":(ZERO_ORIGIN,zs,z["SCOPES"])},b,z

def main():
 p=ArgumentParser(description=__doc__)
 names=("project","sealed-reference","b25-profile-sources","b25-cadence-evidence","zero-profile-sources",
        "zero-cadence-evidence","zero-rom","short-evidence","stock-long-evidence")
 for k in names:p.add_argument("--"+k,required=True,type=Path)
 p.add_argument("--preflight",action="store_true");p.add_argument("--evidence",type=Path);o=p.parse_args()
 must(o.preflight!=(o.evidence is not None),"ONE_OF_PREFLIGHT_OR_NEW_EVIDENCE")
 for k in names:
  name=k.replace("-","_");v=getattr(o,name)
  must(not v.is_symlink(),"NO_SYMLINKED_LOCAL_CONTROL_INPUT");setattr(o,name,v.resolve(strict=True))
 page,rooms,b,z=settings(o)
 if o.preflight:
  probes=[(ZERO_ROUTE,B25_GATE),(B25_ROUTE,ZERO_GATE),(ZERO_ROUTE,{"profile":"ZERO_CAL_2400"}),
    (ZERO_ROUTE,{"profile":ZERO_GATE["profile"],"rom":"untrusted"}),("/api/any",ZERO_GATE)]
  must(all(choose(a,y) is None for a,y in probes),"UNKNOWN_ROUTE_ADMITTED")
  must(choose(B25_ROUTE,B25_GATE)=="B25" and choose(ZERO_ROUTE,ZERO_GATE)=="ZERO_CAL_14400","EXPECTED_ROUTES")
  targets={}
  for name,m,sha_id in (("B25",b,B25_SERVER),("ZERO_CAL_14400",z,ZERO_ADAPTER)):
   targets[name]={"route":m["ROUTE"],"profile":m["PROFILE"],"rom_sha256":m["ROM"],
      "mask_sha256":m["MASK"],"app_adapter_sha256":sha_id,"native_worker_sha256":m["WORKER"],
      "fixture_sha256":m["FIXTURE"],"registration_sha256":m["REG"],
      "pilot_run_id":m["OLD_PROBE"],"pilot_pins":m["PROBE_SOURCE"],"source_pins":m["SOURCES"]}
  print(j({"state":"PREFLIGHT_NO_GUEST","actual_VM_started":False,"combined_page_sha256":PAGE,"old_B25_PAGE_sha256":B25_PAGE,
    "profiles":targets,"route_positives":2,"route_negatives":len(probes),"no_physical_no_FAST_no_map_or_write":True,
    "no_fallback":True}).decode(),end="")
  return
 o.evidence.mkdir(mode=0o700);(o.evidence/"invocations").mkdir(mode=0o700)
 with HTTP(("127.0.0.1",0),Handler) as s:
  s.page=page;s.targets=rooms;s.localhost="127.0.0.1:"+str(s.server_port);s.claim=Lock();s.claimed=False;s.token=secrets.token_urlsafe(32)
  print(j({"listen":"http://"+s.localhost+"/","page_sha256":PAGE,"guest_started":False}).decode(),end="",flush=True)
  s.serve_forever(poll_interval=.1)
if __name__=="__main__":
 try:main()
 except (ValueError,OSError,KeyError,TypeError,IndexError) as e:
  print(j({"state":"PREFLIGHT_REJECTED","reason":str(e)[:160],"actual_VM_started":False,"no_fallback":True}).decode(),end="")
  raise SystemExit(2)
