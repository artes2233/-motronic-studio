"""Distinct, one-claim warm virtual Studio stage. Only exact gas/release model inputs."""
import argparse,os,secrets,subprocess,threading,time,re
from http.server import BaseHTTPRequestHandler,ThreadingHTTPServer
from pathlib import Path
from aba_runtime_guard import BASE,PROFILE,ROM,MASK,WORKER,GUARD,verify,new_launch_spec,pinned,require,j,dec
from aba_gate import B_START,A_RETURN,coord
ROOT="/m31-engine-aba/"
START=ROOT+"start"
ACTION=ROOT+"model-input"
STATUS=ROOT+"status"
SCRIPT=ROOT+"aba_panel.js"
ENV={"PATH":"/usr/bin:/bin","LC_ALL":"C","PYTHONDONTWRITEBYTECODE":"1"}
def exact_route(which,body):
 return which==START and type(body) is dict and body=={"profile":PROFILE}
class Claim:
 def __init__(self):self.lock=threading.Lock();self.used=False
 def take(self):
  with self.lock:
   require(not self.used,"ONE_VIRTUAL_ABA_RUN_PER_EXPLICIT_INVOCATION")
   self.used=True
class InputWindow:
 """The server repeats epoch, action identity, deadline and no retry before child stdin."""
 def __init__(self,rid,clock=time.monotonic_ns):
  self.rid=rid;self.clock=clock;self.active=None;self.deadline_ns=None;self.seen=[]
 def expected(self,seq):
  require(type(seq) is int and seq in (1,2),"B_THEN_A_ACTION_SEQUENCE_ONLY")
  i=B_START if seq==1 else A_RETURN
  return {"profile":PROFILE,"run_id":self.rid,"epoch":1,"seq":seq,"slot":i,
        "target_tick":coord(i),"pedal_permille":150 if seq==1 else 0}
 def open(self,d,deadline):
  require(self.active is None and len(self.seen)<2 and type(deadline) is int and
     0<deadline-self.clock()<=5_000_000_000 and type(d) is dict and d==self.expected(len(self.seen)+1) and
     all(type(d[k]) is type(v) for k,v in self.expected(len(self.seen)+1).items()),"FOREIGN_OR_EXPIRED_NATIVE_OPERATOR_WINDOW")
  self.active=dict(d);self.deadline_ns=deadline
 def clear(self):self.active=self.deadline_ns=None
 def peek(self):return self.active if self.active is not None and self.clock()<self.deadline_ns else None
 def take(self,d):
  a=self.peek()
  require(a is not None and type(d) is dict and d==a and all(type(d[k]) is type(a[k]) for k in a),"EARLY_LATE_FOREIGN_DUPLICATE_OR_WRONG_ABA_ACTION")
  self.clear();self.seen.append(dict(d));return dict(d)
class Session:
 def __init__(self,a,m):
  self.a=a;self.m=m;self.token=secrets.token_urlsafe(32);self.run_id=secrets.token_hex(16)
  self.lock=threading.RLock();self.claim=Claim();self.gate=InputWindow(self.run_id);self.proc=None;self.dir=None
  self.verified=False;self.done=False;self.proof=None
  self.state={"profile":PROFILE,"run_id":self.run_id,"epoch":1,"phase":"NOT_STARTED","current_rpm":None,"current_tps":None}
 def clear(self,phase,**kw):
  self.gate.clear();self.state={**self.state,"phase":phase,"current_rpm":None,"current_tps":None,**kw}
 def snapshot(self):
  return {"state":self.state,"offer":self.gate.peek(),"terminal":self.proof if self.state["phase"]=="CLOSED" else None}
 def trace(self,kind,**kw):
  if self.dir:
   with (self.dir/"aba_studio_host.jsonl").open("ab") as f:f.write(j({"kind":kind,"run_id":self.run_id,"host_monotonic_ns":time.monotonic_ns(),**kw}))
 def write(self,x):self.proc.stdin.write(j(x));self.proc.stdin.flush()
 def start(self):
  with self.lock:
   require(self.a.admit_aba_once==self.a.seal and self.a.evidence is not None and self.proc is None and not self.claim.used,
      "EXPLICIT_INDEPENDENT_EXACT_ABA_GATE_REQUIRED")
   mf,_,_,rows=verify(self.a.matrix,self.a.registration,self.a.seal)
   require(mf==self.m,"REGISTRATION_CHANGED_BEFORE_START")
   self.claim.take();p=self.a.evidence;p.mkdir(mode=0o700);self.dir=p
   self.state["phase"]="STARTING_WARM_IDLE";self.trace("ACTUAL_UI_START_ABA",registration_sha256=self.a.seal)
   try:
    with (p/"aba_guard_stderr.log").open("xb") as err:
     argv,fds=new_launch_spec(rows,p,self.a.seal)
     try:self.proc=subprocess.Popen(argv,env=ENV,stdin=subprocess.PIPE,stdout=subprocess.PIPE,stderr=err,close_fds=True,pass_fds=tuple(fds))
     finally:
      for fd in fds:os.close(fd)
    self.write({"run_id":self.run_id,"registration_sha256":self.a.seal})
    threading.Thread(target=self.read,daemon=True).start()
   except (ValueError,OSError):
    self.clear("HOLD",reason="REGISTERED_ISOLATOR_COULD_NOT_START");raise
   return {"state":self.state,"run_id":self.run_id,"profile":PROFILE,"epoch":1}
 def action(self,a):
  with self.lock:
   require(self.verified and not self.done and self.proc is not None and self.proc.poll() is None,"NO_CURRENT_PRIVATE_WARM_ABA_RUN")
   v=self.gate.take(a);self.clear("ACTION_STAGED");self.trace("ACTUAL_TYPED_UI_ABA_ACTION",input=v);self.write(v)
   return {"run_id":self.run_id,"seq":v["seq"],"status":"STAGED_NOT_APPLIED","native_applied":False}
 def child_event(self,e):
  require(type(e) is dict and e.get("run_id")==self.run_id,"OTHER_CHILD_RUN")
  k=e["kind"]
  if k=="GUARD_ATTESTED":
   require(not self.verified and e["seccomp"]==2 and e["no_new_privileges"]==1 and e["ro_at_use"] is True and
     e["stock_af_inet_probe"]=="DENIED" and e["registration_sha256"]==self.a.seal and
     tuple(e[x] for x in ("rom_sha256","mask_sha256","worker_sha256","guard_sha256"))==(ROM,MASK,WORKER,GUARD),"NO_AT_USE_RO_UNCHANGED_WORKER_GUARD")
   self.verified=True;return
  require(self.verified,"UNATTESTED_EVENT")
  t=e["state"];require(t["run_id"]==self.run_id and t["epoch"]==1 and t["profile"]==PROFILE,"WRONG_CHILD_FRESHNESS_ID")
  for name in ("current_rpm","current_tps"):
   s=t[name]
   if s is not None:require(s["run_id"]==self.run_id and s["epoch"]==1 and s["actual_exact_RX_tick"] is None,"FOREIGN_NATIVE_OBSERVATION")
  if k=="OPERATOR_WINDOW":
   self.gate.open(e["offer"],e["deadline_ns"]);self.state=t;return
  if k in ("STAGED","NATIVE_OBSERVATION"):
   self.gate.clear();self.state=t;return
  if k=="NATIVE_CLOSE_PENDING":
   self.clear("CLOSE_PENDING",tick=e["native_close_tick"]);return
  if k=="HOLD":
   self.clear("HOLD",reason=e.get("reason"));return
  if k=="CLOSED":
   p=e["proof"]
   require(p["profile"]==PROFILE and p["run_id"]==self.run_id and p["registration_sha256"]==self.a.seal and
       p["terminal"]["native_diagnostic"]==p["terminal"]["native_applied"]==120 and p["post_close"]=="NO_FRESH" and
       [x["seq"] for x in self.gate.seen]==[1,2] and p["qualification"]["phase"]=="CLOSED","FALSE_COMPLETE_ABA")
   self.proof=p;self.clear("CLOSE_PENDING");return
  raise ValueError("UNSUPPORTED_PRIVATE_ABA_EVENT")
 def read(self):
  p=self.proc
  try:
   with (self.dir/"aba_guarded_stream.jsonl").open("xb") as out:
    while line:=p.stdout.readline(65537):
     require(len(line)<=65536 and line.endswith(b"\n"),"UNBOUNDED_GUARDED_OUTPUT")
     out.write(line);out.flush();e=dec(line)
     with self.lock:self.trace("ATTESTED_CHILD_EVENT",event=e.get("kind"));self.child_event(e)
  except (TypeError,KeyError,ValueError,IndexError,OSError) as exc:
   with self.lock:self.proof=None;self.clear("HOLD",reason=str(exc))
   p.terminate()
  finally:
   try:code=p.wait(timeout=49)
   except subprocess.TimeoutExpired:p.kill();code=p.wait(timeout=5)
   with self.lock:
    self.done=True;self.clear("CLOSED" if code==0 and self.proof else "HOLD")
    self.trace("ONLY_CHILD_EXIT",status=code,phase=self.state["phase"])
class HTTP(ThreadingHTTPServer):
 daemon_threads=True
 def get_request(self):
  c,p=super().get_request();c.settimeout(3);return c,p
class Handler(BaseHTTPRequestHandler):
 def log_message(self,*_):pass
 def one(self,n):
  q=self.headers.get_all(n,[]);return q[0] if len(q)==1 else None
 def local(self):return self.client_address[0]=="127.0.0.1" and self.one("Host")==self.server.origin
 def auth(self):
  k=self.one("X-ABA-Key")
  return isinstance(k,str) and k.isascii() and secrets.compare_digest(k,self.server.session.token)
 def bytes(self,n,v,mime="application/json; charset=utf-8"):
  b=v if isinstance(v,bytes) else j(v)
  self.send_response(n);self.send_header("Content-Type",mime);self.send_header("Content-Length",str(len(b)))
  self.send_header("Cache-Control","no-store");self.send_header("X-Content-Type-Options","nosniff");self.send_header("X-Frame-Options","DENY")
  self.send_header("Referrer-Policy","no-referrer")
  self.send_header("Content-Security-Policy","default-src 'none'; script-src 'self'; connect-src 'self'; form-action 'none'; base-uri 'none'; frame-ancestors 'none'")
  self.end_headers();self.wfile.write(b)
 def do_GET(self):
  if not self.local():return self.bytes(403,{"error":"LOOPBACK_ONLY"})
  s=self.server.session
  if self.path==ROOT:
   p=pinned(BASE/"aba_panel.html",s.m["application"]["aba_panel.html"]);key=b"__M31_ABA_PRIVATE_KEY__"
   require(p.count(key)==1,"EXACT_PAGE_TOKEN_FIELD")
   return self.bytes(200,p.replace(key,s.token.encode("ascii")),"text/html; charset=utf-8")
  if self.path==SCRIPT:return self.bytes(200,pinned(BASE/"aba_panel.js",s.m["application"]["aba_panel.js"]),"text/javascript; charset=utf-8")
  if self.path==STATUS and self.auth():
   with s.lock:return self.bytes(200,s.snapshot())
  return self.bytes(404,{"error":"ONLY_SEPARATE_A_B_A_ENTRY"})
 def do_POST(self):
  if self.path not in (START,ACTION):return self.bytes(404,{"error":"NO_ROUTE_NO_FALLBACK"})
  if not self.local() or not self.auth() or self.one("Origin")!="http://"+self.server.origin or self.one("Sec-Fetch-Site")!="same-origin":
   return self.bytes(403,{"error":"CURRENT_LOOPBACK_ONLY"})
  n=self.one("Content-Length")
  if not isinstance(n,str) or not re.fullmatch(r"[1-9][0-9]{0,3}",n) or int(n)>2048 or self.one("Content-Type")!="application/json" or self.headers.get_all("Transfer-Encoding"):
   return self.bytes(400,{"error":"TYPED_AND_BOUNDED_MODEL_ACTION_ONLY"})
  try:
   v=dec(self.rfile.read(int(n)));s=self.server.session
   if exact_route(self.path,v):return self.bytes(200,s.start())
   if self.path==ACTION:return self.bytes(200,s.action(v))
   return self.bytes(400,{"error":"WRONG_EXACT_ABA_PROFILE"})
  except (KeyError,ValueError,TypeError,OSError):return self.bytes(409,{"error":"NO_ADMITTED_CURRENT_ABA_ACTION"})
def main():
 p=argparse.ArgumentParser(description=__doc__)
 for n in ("registration","matrix","evidence"):p.add_argument("--"+n,type=lambda q:Path(q).resolve(),required=n!="evidence")
 p.add_argument("--seal",required=True);p.add_argument("--admit-aba-once");p.add_argument("--preflight",action="store_true")
 a=p.parse_args();m,_,_,rows=verify(a.matrix,a.registration,a.seal)
 if a.preflight:
  require(a.admit_aba_once is None and a.evidence is None,"STATIC_ONLY_NO_RUNTIME_PART")
  print(j({"status":"STATIC_ABA_WARM_IDLE_EXACT","native_started":False,"listener_started":False,"registration_sha256":a.seal,
    "immutable_file_count":len(rows),"path":ROOT,"start_route":START,"two_typed_actions":[150,0],"old_routes":"DENIED_NO_FALLBACK"}).decode(),end="")
  return
 require(a.admit_aba_once==a.seal and a.evidence is not None and not a.evidence.exists() and a.evidence.parent.is_dir(),
   "EXPLICIT_INDEPENDENT_ABA_ADMISSION_REQUIRED")
 s=Session(a,m)
 with HTTP(("127.0.0.1",0),Handler) as h:
  h.session=s;h.origin="127.0.0.1:"+str(h.server_port)
  print(j({"live_page":"http://"+h.origin+ROOT,"profile":PROFILE,"registration_sha256":a.seal,"guest_started":False}).decode(),end="",flush=True)
  h.serve_forever(poll_interval=.2)
if __name__=="__main__":main()
