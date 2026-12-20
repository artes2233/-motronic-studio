"""Exact read-only Studio chooser unchanged; add a guarded one-run stock engine entry."""
from pathlib import Path
import argparse, os, re, secrets, subprocess, threading, time, sys
from runtime_trust import BASE,CASE,PROFILE,ROM,MASK,WORKER,GUARD,OLD_CHOOSE,dec,j,pin,validate,from_pinned,require
from immutable_runtime import collect, launch_spec


E_ROOT="/m31-engine/"
E_JS="/m31-engine/combined_engine_panel.js"
E_BIND="/m31-engine/engine_window_binding.js"
E_START="/m31-engine/start"
E_ACT="/m31-engine/model-input"
E_STATUS="/m31-engine/status"
ENV={"PATH":"/usr/bin:/bin","LC_ALL":"C","PYTHONDONTWRITEBYTECODE":"1"}
def boundary_exact(route,body):
 return route==E_START and type(body) is dict and body=={"profile":PROFILE}
def claim_once(s,kind):
 with s.claim:
  require(kind in ("COMPOSED_ENGINE","ORIGINAL_DIAGNOSTIC") and not s.claimed,"ONE_VM_FOR_STUDIO_INVOCATION")
  s.claimed=True

class EngineSession:
 def __init__(self,args,manifest):
  self.a=args;self.m=manifest;self.key=secrets.token_urlsafe(32);self.cid=secrets.token_hex(16);self.lock=threading.RLock()
  self.started=False;self.process=None;self.verified=False;self.offer=None;self.commands=[];self.proof=None;self.dir=None
  self.view={"run_id":self.cid,"profile":PROFILE,"epoch":1,"state":"NOT_STARTED","starter_state":"UNKNOWN","current_rpm":None,"current_tps":None}
 def trace(self,t,**o):
  if self.dir:
   with (self.dir/"studio_host.jsonl").open("ab") as f:f.write(j({"run_id":self.cid,"kind":t,"host_monotonic_ns":time.monotonic_ns(),**o}))
 def launch(self,server):
  with self.lock:
   require(self.a.admit_engine_once==self.a.seal and not self.started,"QUALIFIED_SINGLE_ENGINE_INVOCATION_REQUIRED")
   m,p,proof=validate(self.a.matrix,self.a.manifest,self.a.seal)
   require(m==self.m,"REGISTRATION_TOUCHED_BEFORE_LAUNCH")
   rows=collect(self.a,m,p,proof)
   claim_once(server,"COMPOSED_ENGINE");self.started=True
   o=self.a.evidence; o.mkdir(mode=0o700);self.dir=o
   self.view.update(state="WAIT_NATIVE_ZERO")
   self.trace("STUDIO_ENGINE_UI_IGNITION",registration_sha256=self.a.seal)
   try:
    with (o/"studio_child_stderr.log").open("xb") as err:
     args,fds=launch_spec(rows,o,self.a.seal)
     try:
      self.process=subprocess.Popen(args,env=ENV,stdin=subprocess.PIPE,stdout=subprocess.PIPE,stderr=err,close_fds=True,pass_fds=tuple(fds))
     finally:
      for fd in fds:os.close(fd)
    self.write({"run_id":self.cid,"registration_sha256":self.a.seal})
    threading.Thread(target=self.read,daemon=True).start()
   except (ValueError,OSError):
    self.clear("HOLD",reason="GUARDED_ENGINE_EXECUTOR_UNAVAILABLE")
    raise
   return {"run_id":self.cid,"profile":PROFILE,"epoch":1,"status":"WAIT_NATIVE_ZERO"}
 def write(self,o):
  self.process.stdin.write(j(o));self.process.stdin.flush()
 def snapshot(self):
  return {"view":self.view,"offer":self.offer,"proof":self.proof if self.view["state"]=="CLOSED" else None}
 def clear(self,phase,**more):
  self.offer=None
  self.view={**self.view,"state":phase,"current_rpm":None,"current_tps":None,**more}
 def stage(self,body):
  with self.lock:
   a=self.offer
   require(self.verified and a is not None and type(body) is dict and set(body)==set(a) and body==a and
    all(type(body[k]) is type(a[k]) for k in a) and a["seq"]==len(self.commands)+1 and a["run_id"]==self.cid and
    self.process.poll() is None,"NO_CURRENT_DISTINCT_MODEL_INPUT")
   self.offer=None;self.commands.append(dict(body));self.trace("STUDIO_OPERATOR_ACTION",action=body)
   self.clear("STAGED_NOT_APPLIED");self.write(body)
   return {"run_id":self.cid,"seq":a["seq"],"state":"STAGED_NOT_APPLIED"}
 def event(self,e):
  require(type(e) is dict and e.get("run_id")==self.cid,"UNMATCHED_CHILD_RUN")
  k=e["kind"]
  if k=="GUARD_ATTESTED":
   require(not self.verified and e.get("seccomp")==2 and e.get("no_new_privileges")==1 and e.get("stock_af_inet_probe")=="DENIED" and
    e.get("registration_sha256")==self.a.seal and tuple(e.get(x) for x in ("rom_sha256","mask_sha256","worker_sha256","guard_sha256"))==(ROM,MASK,WORKER,GUARD),
    "APP_WORKER_GUARD_ATTESTATION_FAIL_CLOSED")
   self.verified=True;return
  require(self.verified,"UNTYPED_PRIVATE_EVENT")
  v=e["view"];require(v["run_id"]==self.cid and v["profile"]==PROFILE and v["epoch"]==1,"OTHER_CURRENT_VIEW")
  if k in ("NATIVE_OBSERVATION","OPERATOR_WINDOW","STAGED"):
   for q in ("current_rpm","current_tps"):
    s=v.get(q)
    if s is not None:require(s["run_id"]==self.cid and s["epoch"]==1 and s["primary_source_sha256"] and s["actual_rx_tick"] is None,"OTHER_NATIVE_FRAME")
   self.view={**v};self.offer=None
   if k=="OPERATOR_WINDOW":
    a=e["offer"]
    require(a["profile"]==PROFILE and a["run_id"]==self.cid and a["epoch"]==1 and a["seq"]==len(self.commands)+1 and
       (a["seq"],a["kind"]) in ((1,"MODEL_STARTER_ONLY"),(2,"MODEL_STARTER_ONLY"),(3,"MODEL_PEDAL_ONLY")),"INVALID_OPERATOR_WINDOW_EVENT")
    self.offer=a
   return
  if k=="NATIVE_CLOSE_PENDING":
   self.clear("NATIVE_CLOSE_PENDING");return
  if k=="HOLD":
   self.clear("HOLD",reason=e.get("reason","UNKNOWN"));return
  if k=="CLOSED":
   p=e["proof"];require(v["state"]=="CLOSED" and p["profile"]==PROFILE and p["run_id"]==self.cid and p["registration_sha256"]==self.a.seal and
      [a["seq"] for a in self.commands]==[1,2,3] and p["n_response"]==p["n_applied"]==120 and p["terminal_quality"]=="NO_FRESH","INCOMPLETE_ENGINE_CLOSE")
   self.proof=p;self.clear("NATIVE_CLOSE_PENDING");return
  raise ValueError("UNSUPPORTED_GUARDED_EVENT")
 def read(self):
  p=self.process
  try:
   with (self.dir/"guarded_child_stream.jsonl").open("xb") as out:
    while line:=p.stdout.readline(65537):
     require(len(line)<=65536 and line.endswith(b"\n"),"CHILD_LINE_OUT_OF_BOUND")
     out.write(line);out.flush()
     e=dec(line)
     with self.lock:
      self.trace("PRIVATE_CHILD_EVENT",event=e["kind"]);self.event(e)
  except (ValueError,OSError,KeyError,TypeError,IndexError) as e:
   with self.lock:self.proof=None;self.clear("HOLD",reason=str(e));p.terminate()
  finally:
   try:code=p.wait(timeout=49)
   except subprocess.TimeoutExpired:p.kill();code=p.wait(timeout=5)
   with self.lock:
    self.clear("CLOSED" if code==0 and self.proof is not None else "HOLD")
    self.trace("CHILD_EXIT",code=code,phase=self.view["state"])

def validate_routes(old):
 assert old.choose(old.B25_ROUTE,old.B25_GATE)=="B25" and old.choose(old.ZERO_ROUTE,old.ZERO_GATE)=="ZERO_CAL_14400"
 x={"profile":PROFILE}
 negatives=[(old.B25_ROUTE,x),(old.ZERO_ROUTE,x),(E_START,old.B25_GATE),(E_START,old.ZERO_GATE),
      (E_START,{"profile":"ZERO_CAL_2400"}),(E_START,{**x,"raw":"untrusted"}),(E_ACT,x)]
 assert all(not boundary_exact(a,b) and old.choose(a,b) is None for a,b in negatives)
 from types import SimpleNamespace
 for first,second in (("COMPOSED_ENGINE","ORIGINAL_DIAGNOSTIC"),("ORIGINAL_DIAGNOSTIC","COMPOSED_ENGINE")):
  t=SimpleNamespace(claim=threading.Lock(),claimed=False);claim_once(t,first)
  try:claim_once(t,second)
  except ValueError:pass
  else:raise ValueError("SHARED_GUEST_CLAIM_FAILED")
 return {"exact_engine_route":E_START,"exact_engine_profile":PROFILE,"untouched_legacy_routes":[old.B25_ROUTE,old.ZERO_ROUTE],
  "route_negatives":len(negatives),"shared_claim_both_orders":"PASS","zero_runtime_requested":False}

def serve_registered(a,m,old):
 s=EngineSession(a,m)
 class Handler(old.Handler):
  def secure(self):return self.local() and self.one("Origin")=="http://"+self.server.localhost and self.auth()
  def auth(self):
   x=self.one("X-Composed-Key")
   return isinstance(x,str) and x.isascii() and secrets.compare_digest(x,s.key)
  def post_json(self,code,o):
   b=j(o);self.headers_common(code,"application/json; charset=utf-8",len(b));self.wfile.write(b)
  def do_GET(self):
   if not self.local():return self.bad(403,"LOOPBACK_ONLY")
   if self.path=="/":return super().do_GET()
   if self.path==E_ROOT:
    raw=pin(BASE/"engine_panel.html",m["files"]["engine_panel.html"]);mark=b"</head>"
    require(raw.count(mark)==1,"EXACT_ENGINE_PANEL_HEAD_MARKER")
    insert=b'<meta name="m31-composed-key" content="'+s.key.encode("ascii")+b'"><script src="engine_window_binding.js" defer></script>'
    b=raw.replace(mark,insert+mark)
    self.headers_common(200,"text/html; charset=utf-8",len(b),"default-src 'none'; script-src 'self'; connect-src 'self'; frame-ancestors 'none'; base-uri 'none'; form-action 'none'")
    self.wfile.write(b);return
   if self.path in (E_JS,E_BIND):
    n=self.path.rsplit("/",1)[1];b=pin(BASE/n,m["files"][n])
    self.headers_common(200,"text/javascript; charset=utf-8",len(b));self.wfile.write(b);return
   if self.path==E_STATUS and self.auth():
    with s.lock:return self.post_json(200,s.snapshot())
   return self.bad(404,"EXACT_KNOWN_READ_ONLY_ENGINE_ENTRY_ONLY")
  def do_POST(self):
   if self.path in (old.B25_ROUTE,old.ZERO_ROUTE):
    return self.bad(403,"LEGACY_GUEST_OUTSIDE_THIS_ENGINE_ONLY_INVOCATION")
   if not self.secure():return self.bad(403,"LOCAL_CURRENT_ENGINE_ORIGIN_REQUIRED")
   n=self.one("Content-Length")
   if self.path not in (E_START,E_ACT) or self.one("Content-Type")!="application/json" or self.headers.get_all("Transfer-Encoding") or not isinstance(n,str) or not re.fullmatch(r"[1-9][0-9]{0,3}",n) or int(n)>2048:
    return self.bad(400,"TYPED_BOUNDED_ENGINE_ROUTE_ONLY")
   try:
    b=dec(self.rfile.read(int(n)))
    if self.path==E_START and boundary_exact(self.path,b):return self.post_json(200,s.launch(self.server))
    if self.path==E_ACT:return self.post_json(200,s.stage(b))
    return self.bad(400,"UNQUALIFIED_ENGINE_PROFILE")
   except (ValueError,TypeError,KeyError,OSError):return self.bad(409,"ENGINE_REQUEST_NOT_ADMITTED")
 with old.HTTP(("127.0.0.1",0),Handler) as h:
  h.claim=threading.Lock();h.claimed=False;h.localhost="127.0.0.1:"+str(h.server_port)
  h.token=secrets.token_urlsafe(32)
  h.page=pin(BASE/"original_chooser/START_RU.html",old.PAGE).decode()
  print(j({"live_page":"http://"+h.localhost+E_ROOT,"read_only_chooser_page":"http://"+h.localhost+"/",
   "selected_runtime":PROFILE,"guest_started":False,"legacy_guests_disabled_in_this_invocation":True,
   "registration_sha256":a.seal}).decode(),end="",flush=True)
  h.serve_forever(poll_interval=.1)
def main():
 p=argparse.ArgumentParser(description=__doc__)
 p.add_argument("--matrix",required=True,type=lambda a:Path(a).resolve());p.add_argument("--seal",required=True)
 p.add_argument("--manifest",required=True,type=lambda a:Path(a).resolve());p.add_argument("--evidence",type=lambda a:Path(a).resolve())
 p.add_argument("--preflight",action="store_true");p.add_argument("--admit-engine-once")
 a=p.parse_args()
 m,_,_=validate(a.matrix,a.manifest,a.seal)
 old=from_pinned("exact_untouched_chooser",BASE/"original_chooser/RUN_STUDIO_LONG_CHOOSER.py",OLD_CHOOSE)
 routes=validate_routes(old)
 if a.preflight:
  require(a.admit_engine_once is None and a.evidence is None,"PREFLIGHT_MUST_STAY_STATIC")
  print(j({"status":"READY_FOR_INDEPENDENT_STATIC_REVIEW_NO_GUEST","registration_sha256":a.seal,
     "unchanged_worker_guard_ROM_mask":True,"guest_started":False,"routes":routes,"at_use":"SEALED_BUFFERS_READ_ONLY_NEW_MOUNT_THEN_UNCHANGED_GUARD_THEN_ISOLATED_BOOTSTRAP"}).decode(),end="")
  return
 require(a.admit_engine_once==a.seal and a.evidence and not a.evidence.exists(),"EXACT_ENGINE_ONLY_CLAIM_NOT_EXPLICITLY_AUTHORIZED")
 serve_registered(a,m,old)
if __name__=="__main__":main()
