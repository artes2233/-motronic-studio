"""Separate stock-only ignition/starter UI, one run, loopback and no device API."""
import argparse, os, re, secrets, subprocess, threading, time
from pathlib import Path
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from starter_worker import BASE, STOCK, REGISTRATION_SHA, ROM, MASK, WORKER, GUARD, PROFILE, decode, j, require, integer, scheduled, trusted_inputs, pinned_read

ENV={"PATH":"/usr/bin:/bin","LC_ALL":"C","PYTHONDONTWRITEBYTECODE":"1"}
class OneStarter:
 def __init__(self,a,mf):
  self.a=a;self.audited=mf;self.lock=threading.RLock();self.browser_key=secrets.token_urlsafe(32);self.run_id=secrets.token_hex(16)
  self.process=None;self.claimed=False;self.staged=[];self.attempt_ended=threading.Event()
  self.data={"profile":PROFILE,"rom_sha256":ROM,"mask_sha256":MASK,"phase":"NOT_STARTED","run_id":None,
             "latest":None,"quality":"NO_FRESH","commands_sent":0,"action":None}
  self.tail=None;self.host_file=None;self.native_admitted=False
 def html(self):
  b=pinned_read(BASE/"starter_panel.html",self.audited["application_sources"]["starter_panel.html"])
  require(b.count(b"__EXACT_LOOPBACK_KEY__")==1,"PANEL_KEY_SLOT")
  return b.replace(b"__EXACT_LOOPBACK_KEY__",self.browser_key.encode("ascii"))
 def trace(self,o):
  if self.host_file:
   with self.host_file.open("ab") as h:h.write(j({"host_monotonic_ns":time.monotonic_ns(),**o}))
 def launch(self):
  with self.lock:
   require(not self.claimed and self.process is None and self.data["phase"]=="NOT_STARTED","ONE_REGISTERED_SESSION_ONLY")
   self.claimed=True
   _,v=trusted_inputs(self.a.matrix,self.a.case,self.a.manifest,self.a.seal)
   require(v==self.audited,"RUNTIME_SOURCE_CHANGED_BEFORE_CLAIM")
   self.a.output.mkdir(mode=0o700)
   self.host_file=self.a.output/"starter_host_events.jsonl"
   self.host_file.touch(mode=0o600,exist_ok=False)
   self.data.update(phase="WAIT_NATIVE_ZERO",run_id=self.run_id)
   try:
    with (self.a.output/"starter_child_stderr.log").open("xb") as log:
     self.process=subprocess.Popen(["/usr/bin/python3","-B",str(self.a.case/"guard_offline.py"),"/usr/bin/python3","-B",
       str(BASE/"starter_worker.py"),"--guarded-starter-child",str(self.a.case),str(self.a.matrix),str(self.a.output),
       str(self.a.manifest),self.a.seal],cwd=self.a.case,env=ENV,stdin=subprocess.PIPE,stdout=subprocess.PIPE,stderr=log,close_fds=True)
    self.trace({"kind":"UI_IGNITION_LAUNCH","run_id":self.run_id,"registration_sha256":REGISTRATION_SHA,"runtime_seal":self.a.seal})
    self.send_child({"run_id":self.run_id,"runtime_seal":self.a.seal})
    threading.Thread(target=self.consume,daemon=True).start()
    return dict(self.data)
   except (ValueError,OSError):
    self.data.update(phase="HOLD",latest=None,action=None,quality="NO_FRESH",reason="GUARDED_STARTER_CHILD_NOT_STARTED")
    raise
 def send_child(self,x):self.process.stdin.write(j(x));self.process.stdin.flush()
 def stage(self,q):
  with self.lock:
   action=self.data["action"];pos=len(self.staged)
   require(self.native_admitted and self.process.poll() is None and action is not None and pos in (0,1) and
     type(q) is dict and set(q)=={"run_id","epoch","seq","target_tick","starter"} and q["run_id"]==self.run_id and
     type(q["starter"]) is bool and integer(q["epoch"]) and integer(q["seq"]) and integer(q["target_tick"]) and q==action,
      "NOT_THE_CURRENT_QUALIFIED_STARTER_WINDOW")
   self.staged.append(dict(q))
   self.data.update(phase="STARTER_STAGE_PENDING",latest=None,quality="NO_FRESH",commands_sent=len(self.staged),action=None)
   self.trace({"kind":"UI_STARTER_MODEL_REQUEST","run_id":self.run_id,"request":q})
   self.send_child(q)
   return {"run_id":self.run_id,"requested":q["starter"],"seq":q["seq"],"state":"SUBMITTED_NOT_APPLIED"}
 def event(self,e):
  require(type(e) is dict and e.get("run_id")==self.run_id,"CHILD_EVENT_OTHER_RUN")
  k=e["kind"];s=self.data
  if k=="GUARD_ATTESTED":
   require(not self.native_admitted and e.get("seccomp")==2 and e.get("no_new_privileges")==1 and
       e.get("stock_af_inet_probe")=="DENIED" and e.get("runtime_seal")==self.a.seal and (e.get("rom_sha256"),e.get("mask_sha256"),
          e.get("worker_sha256"),e.get("guard_sha256"))==(ROM,MASK,WORKER,GUARD),"UNQUALIFIED_GUARD_ATTESTATION")
   self.native_admitted=True;s["isolation_attested"]=True
   return
  require(self.native_admitted,"NO_GUARD_ATTESTATION")
  if k=="RPM_OBSERVED":
   p=e["sample"]
   require(p["run_id"]==self.run_id and p["epoch"]==1 and p["kind"]=="PRIMARY_COMPLETE_FRESH_NATIVE_RPM" and
       p["job"]=="STATUS_MOTORDREHZAHL" and integer(p["raw"]) and 0<=p["raw"]<=255 and
       integer(p["response_tick"]) and p["actual_rx_tick"] is None and p["rx_lower"]<=p["rx_upper"]<p["response_tick"] and
       re.fullmatch(r"[0-9a-f]{64}",p["primary_source_sha256"]),"NOT_SAME_RUN_NATIVE_RPM")
   s.update(phase=e["state"],latest=p,display=e["display"],quality="FRESH",action=None,sustain_count=e["sustain_count"])
  elif k in ("READY_STOPPED","READY_RELEASE"):
   q=e["current"];a=e["native_applied"];on=k=="READY_STOPPED";slot=0 if on else 8
   require(e["only_starter"] is on and q==s["latest"] and q["run_id"]==a["run_id"]==self.run_id and
      q["slot"]==a["slot"]==slot and len(self.staged)==(0 if on else 1) and
      e["epoch"]==1 and e["seq"]==(1 if on else 2) and e["target_tick"]==scheduled(1 if on else 9) and
      (q["raw"]==a["crank_halfslot_ticks"]==a["model_rpm_milli"]==0 if on else q["raw"]>0 and a["crank_halfslot_ticks"]>0),
      "REQUIRE_CURRENT_PRIMARY_ZERO_OR_POSITIVE_FOR_STARTER")
   s["phase"]=k
   s["window_primary"]={"sample":q,"native_applied":a}
   s["action"]={"run_id":self.run_id,"epoch":1,"seq":e["seq"],"target_tick":e["target_tick"],"starter":on}
  elif k=="STAGED":
   q=e["ack"]
   require(q["run_id"]==self.run_id and q["seq"]==len(self.staged) and q["native_applied"] is False and q["state"]=="STAGED","STALE_HOST_STAGE")
   s.update(phase="STAGED_NOT_APPLIED",quality="NO_FRESH",latest=None,action=None)
  elif k=="STARTER_MODEL_APPLIED":
   q=e["event"]
   require(len(self.staged) in (1,2) and q["run_id"]==self.run_id and q["seq"]==len(self.staged) and
      q["host_starter_effective"] is self.staged[-1]["starter"] and q["planned_tick"]==self.staged[-1]["target_tick"],"NOT_OBSERVED_UI_ACTION")
   s.update(phase=e["state"],applied=q,quality="NO_FRESH",latest=None,action=None)
  elif k in ("NATIVE_CLOSE_PENDING_ASSERT","CLOSED","HOLD"):
   s.update(phase="HOLD" if k=="HOLD" else "NATIVE_CLOSE_PENDING",quality="NO_FRESH",latest=None,display=None,action=None)
   s.pop("window_primary",None)
   if k=="CLOSED":
    p=e["proof"]
    require(p["run_id"]==self.run_id and p["starter_gate"]=="CLOSED" and p["fresh_after_close"] is False and len(self.staged)==2,
      "UNQUALIFIED_CLOSE_RESULT")
    self.tail=p
   if k=="HOLD":s["reason"]=e.get("reason","UNPROVEN_NATIVE_SESSION")
  else:raise ValueError("UNKNOWN_GUARDED_EVENT")
 def consume(self):
  try:
   with (self.a.output/"starter_guarded_child_primary.jsonl").open("xb") as log:
    while line:=self.process.stdout.readline(65537):
     require(len(line)<=65536 and line.endswith(b"\n"),"GUARDED_LINE_OUT_OF_BOUNDS")
     log.write(line);log.flush()
     e=decode(line)
     with self.lock:
      self.trace({"kind":"CHILD_EVENT_DELIVERED","type":e["kind"],"run_id":e.get("run_id")})
      self.event(e)
  except (ValueError,KeyError,TypeError,OSError,IndexError) as exc:
   with self.lock:
    self.data.update(phase="HOLD",latest=None,display=None,quality="NO_FRESH",action=None,reason=str(exc))
    self.tail=None
   self.process.terminate()
  finally:
   try:ec=self.process.wait(timeout=48)
   except subprocess.TimeoutExpired:self.process.kill();ec=self.process.wait(timeout=5)
   with self.lock:
    self.data.update(phase="CLOSED" if ec==0 and self.tail else "HOLD",latest=None,display=None,quality="NO_FRESH",action=None)
    self.data.pop("window_primary",None)
    if ec==0 and self.tail:
     self.data.update(terminal=self.tail,reason=None)
    elif self.data.get("reason") is None:self.data["reason"]="NO_QUALIFIED_NATIVE_CLOSE"
    self.trace({"kind":"CHILD_PROCESS_EXIT","run_id":self.run_id,"exit":ec,"phase":self.data["phase"]})
    self.attempt_ended.set()

class Handler(BaseHTTPRequestHandler):
 def log_message(self,*args):pass
 def h(self,k):
  q=self.headers.get_all(k) or [];return q[0] if len(q)==1 else None
 def send(self,code,o,typ="application/json; charset=utf-8"):
  b=o if type(o) is bytes else j(o)
  self.send_response(code);self.send_header("Content-Type",typ);self.send_header("Content-Length",str(len(b)))
  self.send_header("Cache-Control","no-store");self.send_header("X-Content-Type-Options","nosniff")
  self.send_header("X-Frame-Options","DENY");self.send_header("Referrer-Policy","no-referrer")
  self.send_header("Content-Security-Policy","default-src 'none'; script-src 'self'; connect-src 'self'; frame-ancestors 'none'; base-uri 'none'; form-action 'none'")
  self.end_headers();self.wfile.write(b)
 def local(self):return self.client_address[0]=="127.0.0.1" and self.h("Host")==self.server.local_host
 def authed(self):return secrets.compare_digest(self.h("X-Model-Key") or "",self.server.station.browser_key)
 def do_GET(self):
  s=self.server.station
  if not self.local():return self.send(403,{"error":"LOOPBACK_ONLY"})
  if self.path=="/":return self.send(200,s.html(),"text/html; charset=utf-8")
  if self.path=="/starter_panel.js":
   return self.send(200,pinned_read(BASE/"starter_panel.js",s.audited["application_sources"]["starter_panel.js"]),"text/javascript; charset=utf-8")
  if self.path=="/status" and self.authed():
   with s.lock:return self.send(200,s.data)
  return self.send(404,{"error":"NOT_FOUND"})
 def do_POST(self):
  s=self.server.station
  if not self.local() or not self.authed() or self.h("Origin")!="http://"+self.server.local_host or self.h("Sec-Fetch-Site")!="same-origin":
   return self.send(403,{"error":"LOOPBACK_SAME_ORIGIN_ONLY"})
  n=self.h("Content-Length") or ""
  if self.h("Transfer-Encoding") or self.h("Content-Type")!="application/json" or not n.isascii() or not n.isdigit() or not 1<=int(n)<=2048:
   return self.send(400,{"error":"INVALID_BOUNDED_MODEL_INPUT"})
  try:
   self.connection.settimeout(3.0);q=decode(self.rfile.read(int(n)))
   if self.path=="/start" and q=={}:return self.send(200,s.launch())
   if self.path=="/starter":return self.send(200,s.stage(q))
   return self.send(404,{"error":"NO_DEVICE_OR_ARBITRARY_REQUEST_INTERFACE"})
  except (ValueError,KeyError,TypeError,OSError):return self.send(409,{"error":"EXACT_MODEL_ACTION_NOT_ADMITTED"})
def arguments(argv=None):
 p=argparse.ArgumentParser()
 for n in ("matrix","case","manifest","output"):p.add_argument("--"+n,type=lambda x:Path(x).resolve(),required=True)
 p.add_argument("--seal",required=True);p.add_argument("--preflight-only",action="store_true");return p.parse_args(argv)
def qualify(a):
 require(re.fullmatch(r"[0-9a-f]{64}",a.seal),"RUNTIME_SEAL_REQUIRED")
 require(a.output.parent.is_dir() and not a.output.exists(),"FRESH_PRIVATE_OUTPUT_REQUIRED")
 return trusted_inputs(a.matrix,a.case,a.manifest,a.seal)[1]
def main():
 a=arguments();mf=qualify(a)
 if a.preflight_only:
  print(j({"phase":"STATIC_PREFLIGHT_ONLY","guest_started":False,"registration":REGISTRATION_SHA,"runtime_seal":a.seal,"exact_profiles":[PROFILE]}).decode(),end="")
  return
 st=OneStarter(a,mf)
 with ThreadingHTTPServer(("127.0.0.1",0),Handler) as h:
  h.station=st;h.local_host="127.0.0.1:"+str(h.server_port)
  print(j({"url":"http://"+h.local_host+"/","guest_started":False,"phase":"NOT_STARTED"}).decode(),end="",flush=True)
  h.serve_forever()
if __name__=="__main__":main()
