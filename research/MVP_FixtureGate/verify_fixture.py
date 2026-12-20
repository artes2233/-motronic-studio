#!/usr/bin/env python3
"""Read-only acceptance of the pinned B25 ADC fixture, not arbitrary scenarios."""
import argparse, csv, hashlib, io, json, pathlib, sys
TRACE_SHA='1036bca90a41bc4e17c2a006f87d7d9bfd051da8ad4d876490bac63a4e4b201a'
SCENARIO_SHA='df8212582a5979008d5b6d8ff0940a52f97adabdd11a8e430b6d44811db79531'
ROM_SHA='57302f5be00760fae50a1a4e033a19ba7206b0709201f44d5e21f086f4536822'
MASK_SHA='5923ed1baf97bf52dcd9b01f62e9414239412af846ad310ae63c539a473e61b8'
EXPECTED=dict(x.split('=') for x in 'status=complete steps=2681093 model_cycles=36000014 events=17504/17504 resets=0 watchdog=0 HSI_lost=0 HSO_overwrite=0 overruns=0 collisions=0 ROM_check=PASS final_4472_raw=8000 final_CD_raw=50 board_frames=446 mask=stock_B25 offline_no_uart_client=1'.split())
def require(ok,msg):
    if not ok: raise ValueError(msg)
def bounded(path,limit):
    require(path.is_file() and not path.is_symlink(),'missing or non-regular input: '+str(path))
    with path.open('rb') as f: b=f.read(limit+1)
    require(len(b)<=limit,'input exceeds limit: '+str(path)); return b
def sha(b): return hashlib.sha256(b).hexdigest()
def audit(trace,summary,scenario=None):
    require(sha(trace)==TRACE_SHA,'trace SHA differs from pinned fixture')
    d={}
    for t in summary.decode('utf-8-sig').split():
        require(t.count('=')==1,'invalid summary token'); k,v=t.split('='); require(k not in d,'duplicate summary key'); d[k]=v
    require(d==EXPECTED,'summary differs from pinned fixture')
    rows=list(csv.DictReader(io.StringIO(trace.decode('ascii')),delimiter=';'))
    require(len(rows)==2250,'unexpected trace row count')
    require(rows[0]['cycles']=='0' and rows[0]['step']=='0','unexpected beginning')
    last=rows[-1]; require(all(last[k]==d[v] for k,v in [('cycles','model_cycles'),('step','steps'),('4472','final_4472_raw'),('CD','final_CD_raw')]),'terminal state mismatch')
    if scenario is not None:
        require(sha(scenario)==SCENARIO_SHA,'scenario SHA mismatch')
        require(len(scenario.splitlines())==17504,'scenario event count mismatch')
    return {'status':'PASS_PINNED_CONTENT','trace_sha256':sha(trace),'summary_sha256':sha(summary),'scenario_sha256':sha(scenario) if scenario is not None else None,'rows':len(rows),'final':{k:last[k] for k in ['cycles','step','4472','CD','457C','R8C','44D8']},'execution_origin':'UNPROVEN_BY_CONTENT','windows_job_controls':'NOT_CHECKED','physical_measurement':False,'note':'Exact archived content equality does not authenticate a new Windows run or its executable.'}
def main():
    p=argparse.ArgumentParser(description=__doc__); p.add_argument('trace',type=pathlib.Path); p.add_argument('summary',type=pathlib.Path); p.add_argument('--scenario',type=pathlib.Path); a=p.parse_args()
    try: print(json.dumps(audit(bounded(a.trace,4*1024*1024),bounded(a.summary,16384),bounded(a.scenario,4*1024*1024) if a.scenario else None),indent=2)); return 0
    except (ValueError,OSError,UnicodeError,KeyError) as e: print(json.dumps({'status':'REJECTED','reason':str(e)}),file=sys.stderr); return 1
if __name__=='__main__': sys.exit(main())
