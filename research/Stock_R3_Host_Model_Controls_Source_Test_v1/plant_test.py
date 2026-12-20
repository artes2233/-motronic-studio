"""Tests exact host physics / Plant class only. NO imported runner, subprocess or native VM."""
import ast, collections, copy, decimal, hashlib, importlib.util, json, pathlib, tempfile, sys, zipfile
from stock_r3_model_controls import Mailbox, Refusal, candidate_plant, T0, GAP
project=pathlib.Path(sys.argv[1])
assert hashlib.sha256(project.read_bytes()).hexdigest()=="b23f7b7919959330cc9d405a494cbde6deb833bc4cdbed1756d0b7a12882528a"
with zipfile.ZipFile(project) as z, tempfile.TemporaryDirectory() as td:
 p=pathlib.Path(td)
 for name,sha in (("engine_physics.py","4e99909f7adb90b305fbcc6de963439c8bc7df7b49d828e93d1b7d7c24299532"),("normal_dme31.json","fdfaf316ae5ef8a31e0e59ce77fb63403aed41e9385a45f83698edb91124cf60")):
  b=z.read("tools/r3/"+name);assert hashlib.sha256(b).hexdigest()==sha;(p/name).write_bytes(b)
 spec=importlib.util.spec_from_file_location("pinned_m50",p/"engine_physics.py")
 physics=importlib.util.module_from_spec(spec);sys.modules[spec.name]=physics;spec.loader.exec_module(physics)
 src=z.read("tools/r3/engine_dme31_bridge.py")
 assert hashlib.sha256(src).hexdigest()=="018cd09359277cfc18ad6c99873430b4a075f8bc04c14eed090e2c4e916d9aa7"
 tree=ast.parse(src)
 node,=[n for n in tree.body if isinstance(n,ast.ClassDef) and n.name=="Plant"]
 def need(ok,msg):
  if not ok:raise ValueError(msg)
 ns=dict(M50B25Physics=physics.M50B25Physics,copy=copy,decimal=decimal,need=need,LEAD=320000,
    ANGLE="STATUS_ZUENDWINKEL",rnd=lambda x:round(x,9),
    SENSORS=("ADC0","ADC2","ADC3","ADC6","MUX0","MUX1"),
    SOURCE_KEYS=("adc0_maf","adc2_tps","adc3_ubatt","adc6_o2","mux0_iat","mux1_raw"))
 exec(compile(ast.Module(body=[node],type_ignores=[]),"exact R3 Plant AST only","exec"),ns)
 run="12"*16
 m=Mailbox(run); plant=candidate_plant(ns["Plant"])(m,feedback=False)
 # JSON-lines test-only request/reply in this host process. No sockets or guest.
 for line in sys.stdin:
  x=json.loads(line)
  try:
   op=x["op"]
   if op=="status": out=m.status(x["run_id"])
   elif op=="stage": out=m.stage(x["body"])
   elif op=="advance": out=plant.advance(x["slot"],T0+x["slot"]*GAP)
   elif op=="close": m.close();out=m.status(run)
   else:raise AssertionError(op)
   answer={"ok":True,"result":out}
  except Refusal as e:answer={"ok":False,"error":str(e)}
  print(json.dumps(answer),flush=True)
