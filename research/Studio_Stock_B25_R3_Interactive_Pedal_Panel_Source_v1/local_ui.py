"""Candidate test-only loopback UI transport; exact named routes and internal guarded child."""
import argparse, json, os, re, secrets, subprocess, threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from preflight import ENV, ROOT, require, sha, verify_sources
from worker_host import B25, WINDOW_SLOT, exact_json
UI=ROOT/"ui"
def require_child_run(event,run_id):
 require(type(event) is dict and type(run_id) is str and re.fullmatch(r"[0-9a-f]{32}",run_id),"TRUSTED_CHILD_RUN_JOIN")
 fields={
  "RUNNING_OPERATOR_WINDOW":("run_id","status"),
  "STAGED":("ack",),
  "HOST_STEP":("status",),
  "BOUND_PROOF":("applied","frame"),
  "CLOSED":("status",),
  "UNKNOWN":("status",),
  "TERMINAL":("run_id",),
 }.get(event.get("kind"))
 require(fields is not None,"TRUSTED_CHILD_RUN_JOIN")
 if "run_id" in event:require(type(event["run_id"]) is str and event["run_id"]==run_id,"TRUSTED_CHILD_RUN_JOIN")
 for field in fields:
  value=event.get(field)
  if field!="run_id":
   require(type(value) is dict,"TRUSTED_CHILD_RUN_JOIN")
   value=value.get("run_id")
  require(type(value) is str and value==run_id,"TRUSTED_CHILD_RUN_JOIN")

class OneRun:
 def __init__(self,args):
  self.a=args;self.c=threading.Condition();self.data={"phase":"NOT_STARTED"};self.child=None
  self.run_id=secrets.token_hex(16);self.submitted=False;self.key=secrets.token_urlsafe(32);self.ack=None
 def start(self):
  with self.c:
   require(self.child is None and self.data["phase"]=="NOT_STARTED","ONE_ADMITTED_RUN_ONLY")
   self.a.output.mkdir(mode=0o700)
   args=["/usr/bin/python3","-B",str(self.a.case/"guard_offline.py"),"/usr/bin/python3","-B",str(ROOT/"worker_host.py"),
         "--approved-guarded-child",str(self.a.case),str(self.a.matrix),str(self.a.output),self.a.approved_preflight_sha256]
   err=(self.a.output/"candidate_host_stderr.log").open("xb")
   try:self.child=subprocess.Popen(args,stdin=subprocess.PIPE,stdout=subprocess.PIPE,stderr=err,env=ENV,cwd=self.a.case)
   finally:err.close()
   self.data={"phase":"STARTING","run_id":self.run_id};self.write({"run_id":self.run_id,"preflight_sha256":self.a.approved_preflight_sha256})
   threading.Thread(target=self.consume,daemon=True).start()
   return self.data
 def write(self,obj):
  self.child.stdin.write((json.dumps(obj,separators=(",",":"))+"\n").encode());self.child.stdin.flush()
 def consume(self):
  try:
   with (self.a.output/"candidate_host_primary.jsonl").open("xb") as trace:
    while line:=self.child.stdout.readline(64*1024):
     trace.write(line);trace.flush()
     e=exact_json(line);kind=e["kind"]
     require_child_run(e,self.run_id)
     with self.c:
      if kind=="RUNNING_OPERATOR_WINDOW":
       self.data={"phase":"RUNNING","run_id":self.run_id,"rom_sha256":B25,"ui_epoch":1,"status":e["status"],
                  "capabilities":e["native_capabilities"]}
      elif kind=="STAGED":self.ack=e["ack"]
      elif kind=="HOST_STEP":self.data={**self.data,"phase":"ACTING","status":e["status"]}
      elif kind=="BOUND_PROOF":
       self.data={**self.data,"phase":"ACTING","applied":e["applied"],"frame":e["frame"],
                  "pedal_changed_adc2":e["pedal_changed_adc2"]}
      elif kind in ("CLOSED","TERMINAL","UNKNOWN"):
       self.data={"phase":"CLOSED" if kind=="CLOSED" or (kind=="TERMINAL" and e["status"]=="PASS") else "UNKNOWN",
                  "run_id":self.run_id,"terminal":e}
      self.c.notify_all()
  except Exception:
   self.child.terminate()
  finally:
   self.child.wait()
   with self.c:
    if self.data["phase"]!="CLOSED":self.data={"phase":"UNKNOWN","run_id":self.run_id}
    self.c.notify_all()
 def stage(self,x):
  with self.c:
   q=self.data
   require(q["phase"]=="RUNNING" and not self.submitted and type(x) is dict and
      set(x)=={"run_id","seq","target_tick","controls"} and x["run_id"]==self.run_id and type(x["seq"]) is int and x["seq"]==1
      and type(x["target_tick"]) is int and x["target_tick"]==q["status"]["next_target_tick"],"NOT_CURRENT_OPERATOR_WINDOW")
   v=x["controls"]; require(type(v) is dict and set(v)=={"pedal_permille","brake_permille","starter","ambient_deci_c"}
      and type(v["starter"]) is bool and v["starter"] is False and type(v["ambient_deci_c"]) is int and v["ambient_deci_c"]==200
      and type(v["pedal_permille"]) is int and 0<=v["pedal_permille"]<=250 and type(v["brake_permille"]) is int and 0<=v["brake_permille"]<=400
      and bool(v["pedal_permille"] or v["brake_permille"]),"PEDAL_AND_BRAKE_ONLY")
   self.submitted=True
   self.data={**self.data,"phase":"ACTING"};self.write(x)
   require(self.c.wait_for(lambda:self.ack is not None or self.data["phase"] in ("CLOSED","UNKNOWN"),timeout=1.5)
           and self.ack is not None,"NO_CONFIRMED_HOST_ACK")
   return self.ack
 def page(self):
  raw=(UI/"index.html").read_text()
  return raw.replace("connect-src 'none'","connect-src 'self'").replace("</head>",
    '<meta name="m31-local-key" content="'+self.key+'"><script defer src="./adapter.js"></script></head>').replace(
     '<p class="eyebrow">','<button type="button" id="m31-start">Запустить один допущенный виртуальный опыт</button><p role="status" id="m31-run-state"></p><p class="eyebrow">').replace(
     'max="1000" step="1" value="0" data-m="pedal_amp"','max="250" step="1" value="0" data-m="pedal_amp"').replace(
     'max="1000" step="1" value="0" data-m="brake_amp"','max="400" step="1" value="0" data-m="brake_amp"')
class Handler(BaseHTTPRequestHandler):
 def log_message(self,*a):pass
 def send_any(self,code,value,mime="application/json"):
  b=value if isinstance(value,bytes) else json.dumps(value,separators=(",",":")).encode()
  self.send_response(code);self.send_header("Content-Type",mime);self.send_header("Content-Length",str(len(b)))
  self.send_header("Cache-Control","no-store");self.send_header("X-Content-Type-Options","nosniff")
  self.send_header("X-Frame-Options","DENY");self.end_headers();self.wfile.write(b)
 def h(self,k):
  a=self.headers.get_all(k) or [];return a[0] if len(a)==1 else None
 def local(self):return self.client_address[0]=="127.0.0.1" and self.h("Host")==self.server.localhost
 def do_GET(self):
  if not self.local():return self.send_any(403,{"error":"LOOPBACK_ONLY"})
  x=self.server.run
  if self.path=="/":return self.send_any(200,x.page().encode(),"text/html; charset=utf-8")
  if self.path in ("/model-ui.js","/controls-panel.js","/adapter.js","/controls.css"):
   data=(UI/self.path[1:]).read_bytes()
   if self.path=="/controls-panel.js":
    mark=b"const h=document.getElementById('m31-model-controls');if(h)mount(h);"
    require(data.count(mark)==1,"EXACT_PANEL_BOOTSTRAP")
    data=data.replace(mark,b"").replace("Такт запроса".encode(),"Нижняя граница RX (точный такт неизвестен)".encode()) # Candidate disables upstream offline automount; standalone UI is unchanged.
   return self.send_any(200,data,"text/css" if self.path.endswith(".css") else "application/javascript")
  if self.path=="/status" and secrets.compare_digest(self.h("X-Model-Key") or "",x.key):
   with x.c:return self.send_any(200,x.data)
  return self.send_any(404,{"error":"NOT_FOUND"})
 def do_POST(self):
  x=self.server.run
  if not self.local() or self.h("Origin")!="http://"+self.server.localhost or self.h("Sec-Fetch-Site")!="same-origin" or not secrets.compare_digest(self.h("X-Model-Key") or "",x.key):
   return self.send_any(403,{"error":"MODEL_ORIGIN"})
  size=self.h("Content-Length") or ""
  if self.h("Transfer-Encoding") or self.h("Content-Type")!="application/json" or not size.isdecimal() or not 1<=int(size)<=2048:
   return self.send_any(400,{"error":"REQUEST_BOUND"})
  try:
   req=exact_json(self.rfile.read(int(size)))
   if self.path=="/start" and req=={}:return self.send_any(200,x.start())
   if self.path=="/control":return self.send_any(200,x.stage(req))
   return self.send_any(404,{"error":"NOT_FOUND"})
  except (ValueError,OSError):return self.send_any(409,{"error":"MODEL_CONTROL_NOT_ADMITTED"})
def main():
 p=argparse.ArgumentParser()
 for n in ("case","matrix","output"):p.add_argument("--"+n,type=lambda x:Path(x).resolve(),required=True)
 p.add_argument("--approved-preflight-sha256",required=True)
 a=p.parse_args()
 require(bool(re.fullmatch(r"[a-f0-9]{64}",a.approved_preflight_sha256)) and
         sha((a.case/"PREFLIGHT.json").read_bytes())==a.approved_preflight_sha256,"APPROVED_PREFLIGHT_SHA_REQUIRED")
 verify_sources(a.case,a.matrix,json.loads((a.case/"PREFLIGHT.json").read_text()))
 require(not a.output.exists(),"EVIDENCE_MUST_BE_FRESH")
 with ThreadingHTTPServer(("127.0.0.1",0),Handler) as s:
  s.run=OneRun(a);s.localhost="127.0.0.1:"+str(s.server_port)
  print(json.dumps({"url":"http://"+s.localhost+"/","native_guest_started":False}),flush=True)
  s.serve_forever()
if __name__=="__main__":main()
