"""Existing exact ABA route/page and synthetic current-window gate; no eligible native launch."""
from types import SimpleNamespace
from pathlib import Path
import argparse,json,threading,http.client
from aba_studio import ROOT,START,STATUS,SCRIPT,ACTION,PROFILE,Session,InputWindow,Claim,HTTP,Handler,exact_route
from aba_runtime_guard import BASE,verify,require,j
a=argparse.ArgumentParser()
a.add_argument("--matrix",required=True,type=lambda x:Path(x).resolve())
a.add_argument("--seal",required=True)
z=a.parse_args();m,_,_,rows=verify(z.matrix,BASE/"ABA_RUNTIME_REGISTRATION.json",z.seal)
positive=[]
def ok(name,yes):
 assert yes,name;positive.append(name)
def reject(name,fn):
 try:fn()
 except ValueError:positive.append(name)
 else:raise AssertionError(name)
rid="a"*32; clock=[10**9];w=InputWindow(rid,clock=lambda:clock[0])
gas=w.expected(1);ret=w.expected(2)
reject("early gas without active private witnessed window",lambda:w.take(gas))
reject("early return window before the actual gas stage",lambda:w.open(ret,clock[0]+100))
reject("forged deadline exceeding existing five seconds",lambda:w.open(gas,clock[0]+5_000_000_001))
w.open(gas,clock[0]+5_000_000_000)
reject("foreign UUID despite exact format",lambda:w.take({**gas,"run_id":"b"*32}))
reject("stale epoch",lambda:w.take({**gas,"epoch":2}))
reject("wrong amplitude",lambda:w.take({**gas,"pedal_permille":210}))
reject("unexpected extra action field",lambda:w.take({**gas,"ignition":True}))
reject("wrong target tick",lambda:w.take({**gas,"target_tick":gas["target_tick"]-1}))
reject("wrong bool typed as sequence",lambda:w.take({**gas,"seq":True}))
reject("new return while gas offer remains active",lambda:w.take(ret))
ok("one exact gas stage admitted",w.take(gas)==gas)
reject("duplicate gas does not survive current epoch",lambda:w.take(gas))
w.open(ret,clock[0]+50)
clock[0]+=50
reject("late return at deadline equality",lambda:w.take(ret))
ok("late reject forwards no return",w.seen==[gas])
clock=[10**9];k=InputWindow(rid,lambda:clock[0]);k.open(gas,clock[0]+100);k.take(gas);k.open(ret,clock[0]+100);k.take(ret)
ok("exact gas and release in order only",k.seen==[gas,ret])
reject("duplicate return denied",lambda:k.take(ret))
claim=Claim();claim.take();reject("second claim denied",claim.take)
for p,v in (("/api/m31-virtual-b25-long/start",{"profile":"VIRTUAL_DME31_60S"}),("/m31-engine/start",{"profile":"STOCK_B25_R3_ZERO_START_THEN_PEDAL"}),
            ("/api/m31-virtual-zero14400-long/start",{"profile":"ZERO_CAL_14400_VIRTUAL_DME31_60S"}),
            (START,{"profile":"STOCK_B25_R3_ZERO_START_THEN_PEDAL"})):
 assert not exact_route(p,v)
ok("no legacy or cross-profile fallback in dispatcher",True)
args=SimpleNamespace(admit_aba_once=None,seal=z.seal,evidence=None,matrix=z.matrix,registration=BASE/"ABA_RUNTIME_REGISTRATION.json")
station=Session(args,m)
with HTTP(("127.0.0.1",0),Handler) as s:
 s.session=station;s.origin="127.0.0.1:"+str(s.server_port)
 t=threading.Thread(target=s.serve_forever,daemon=True); t.start()
 def client(method,p,data=None,token=True,origin=None):
  h={"Origin":"http://"+s.origin if origin is None else origin,"Sec-Fetch-Site":"same-origin"}
  if token:h["X-ABA-Key"]=station.token
  if data is not None:h["Content-Type"]="application/json"
  c=http.client.HTTPConnection("127.0.0.1",s.server_port,timeout=4)
  try:
   c.request(method,p,body=j(data) if data is not None else None,headers=h)
   r=c.getresponse();return r.status,r.read()
  finally:c.close()
 try:
  status,h=client("GET",ROOT,token=False)
  ok("verified exact HTML has only local ABA operator controls",status==200 and b'aba-gas' in h and b'aba-release' in h and b'aba_panel.js' in h)
  ok("verified actual JS serves but preflight does not attach a worker",client("GET",SCRIPT,token=False)[0]==200 and station.proc is None)
  ok("status refuses unauthenticated local traffic",client("GET",STATUS,token=False)[0]==404)
  ok("old generic start route absent at actual loopback boundary",client("POST","/start",{"profile":PROFILE})[0]==404)
  ok("wrong exact profile refused before claim",client("POST",START,{"profile":"WRONG_PROFILE"})[0]==400 and not station.claim.used)
  ok("foreign Origin refused at actual loopback boundary",client("POST",START,{"profile":PROFILE},origin="http://wrong.local")[0]==403)
  ok("exact profile cannot start in static station without explicit future admission",client("POST",START,{"profile":PROFILE})[0]==409 and not station.claim.used)
  ok("early gas denied at actual loopback route while no child exists",client("POST",ACTION,gas)[0]==409 and station.proc is None)
 finally:s.shutdown();t.join(3)
print(j({"status":"PASS_ACTUAL_LOOPBACK_NO_GUEST_AND_SYNTHETIC_WINDOW","checks":positive,"count":len(positive),"guest_started":False,
  "registration_sha256":z.seal,"source_snapshotted_files":len(rows)}).decode(),end="")
