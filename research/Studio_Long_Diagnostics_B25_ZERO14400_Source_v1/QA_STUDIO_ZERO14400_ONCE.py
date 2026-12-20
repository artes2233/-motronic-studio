#!/usr/bin/env python3
"""Run the exact localhost UI once in Node and capture its independent display probes."""
from argparse import ArgumentParser
from pathlib import Path
import json
import selectors
import subprocess

HERE=Path(__file__).resolve().parent
def main():
 p=ArgumentParser(description=__doc__)
 p.add_argument("--node",default="node");p.add_argument("--report",type=Path,required=True)
 args, launch=p.parse_known_args()
 proc=subprocess.Popen(["/usr/bin/python3","-I","-B",str(HERE/"RUN_STUDIO_LONG_CHOOSER.py"),*launch],
      stdout=subprocess.PIPE,stderr=None,text=True,cwd=HERE)
 try:
  with selectors.DefaultSelector() as s:
   s.register(proc.stdout,selectors.EVENT_READ)
   if not s.select(10):raise RuntimeError("LOCAL_APP_DID_NOT_START")
  r=json.loads(proc.stdout.readline());assert r["guest_started"] is False
  print(json.dumps({"app_ready":r},ensure_ascii=False),flush=True)
  ix=launch.index("--evidence");ev=Path(launch[ix+1]).resolve()
  with args.report.open("xb") as f:
   result=subprocess.run([args.node,str(HERE/"test_studio_zero14400_actual_once.cjs"),r["listen"],str(ev),str(args.report)+".checkpoints.jsonl"],stdout=f,timeout=108,check=False,cwd=HERE)
  if result.returncode:
   raise RuntimeError("STUDIO_ENTRY_ACCEPTANCE_FAILED")
  out=json.loads(args.report.read_bytes())
  print(json.dumps({"run_id":out["native_receipt"]["run_id"],"pre_terminal_visible_snapshots":len(out["snapshots"]),
   "UI_live_native_observations":out["observations_delivered_during_VM"],
   "final":out["final"],"gui":out["gui"]},ensure_ascii=False),flush=True)
 finally:
  # Exact app limits the runner itself. No implicit retry.
  if proc.poll() is None:proc.terminate()
  proc.wait(timeout=8)
if __name__=="__main__":main()
