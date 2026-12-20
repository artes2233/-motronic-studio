from pathlib import Path
from argparse import ArgumentParser
from hashlib import sha256
import json,selectors,subprocess,time
H=Path(__file__).resolve().parent
PIN="2f6f5e5facc8e1ba9cc142322dea609ca732afafaaca79891ed2b8ee84aa1cac"
R3="/tmp/m31-stock-b25-r3-candidate.199EmBNQ"
def main():
 p=ArgumentParser()
 p.add_argument("--candidate",type=Path,required=True);p.add_argument("--case",type=Path,required=True)
 p.add_argument("--matrix",type=Path,required=True);p.add_argument("--output",type=Path,required=True)
 p.add_argument("--report",type=Path,required=True);a=p.parse_args()
 assert not a.output.exists() and not a.report.exists()
 case=a.case.resolve();expected=sha256((case/"PREFLIGHT.json").read_bytes()).hexdigest()
 assert expected==PIN
 proc=subprocess.Popen(["/usr/bin/python3","-B",str(a.candidate/"local_ui.py"),"--case",str(case),"--matrix",str(a.matrix),
    "--output",str(a.output),"--approved-preflight-sha256",PIN],stdout=subprocess.PIPE,stderr=None,text=True,cwd=a.candidate)
 try:
  with selectors.DefaultSelector() as s:
   s.register(proc.stdout,selectors.EVENT_READ);assert s.select(10),"LOCAL_UI_START_NOT_READY"
  start=json.loads(proc.stdout.readline());assert start["native_guest_started"] is False
  print(json.dumps({"candidate_listener_only":start},ensure_ascii=False),flush=True)
  rec=subprocess.run(["node",str(H/"test_stock_engine_user_path.cjs"),start["url"],str(a.output),str(a.report)],
                     cwd=H,timeout=75,check=False)
  if rec.returncode:
   raise RuntimeError("ACTUAL_ENGINE_USER_PATH_FAILED")
  closure=a.output/"candidate_host_primary.jsonl"
  until=time.monotonic()+7.0
  while time.monotonic()<until:
   with closure.open() as f: x=[json.loads(line) for line in f if line.strip()]
   terminal=[q for q in x if q["kind"]=="TERMINAL"]
   if terminal:
    assert len(terminal)==1 and terminal[0]["status"]=="PASS" and x[-1]==terminal[0]
    print(json.dumps({"actual_host_terminal":terminal[0]},ensure_ascii=False),flush=True);break
   time.sleep(.035)
  else:raise RuntimeError("Native UI cleared, but final trusted terminal receipt was not observed")
 finally:
  if proc.poll() is None:proc.terminate()
  proc.wait(timeout=8)
if __name__=="__main__":main()
