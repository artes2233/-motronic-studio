"""MVP-CPU-02: read-only export from the exact coordinator archive. Python 3."""
import csv,hashlib,io,json,re,sys,zipfile
from pathlib import Path
PIN="500f7b7acfc50fabc7f4dc3598d88916b7b283607549f53f3689fd10f55dff30"
TRACE={"base":"80ea649c1f6585bed205bb0a4bc08b57b7d3a2d99ba68a3fc21ce8cb15a08372","aba":"2b16518a3ec491969dd29a8e3df9335c55b5a12c4600697a1f11af0e3b88d905"}
TAPE={"base":"86f955220e8755488cc237c6e5392763c8af954d198df59e19954870ff4fa93a","aba":"86cce467f4b9054a3b1dce2d974d4c39b3dca37b380417f0b9b83743b2f415af"}
WORDS=set("R8C 44CC 457C 44D0 44DE 4114 R68 4472 44CE 44D8 4526 4528 452A 452C".split())
BYTES=set("D2 D4 D5 CB CD 4006 4643 B6 B7 C1 C2 4649 A8 A9 400E 46CE".split())
STATE={"timer2":"c.t2count","baud":"c.baud","watchdog":"c.wd_resets"}
FIELDS="timer2 D2 D4 D5 CB CD R8C 4006 44CC 457C 44D0 44DE 4114 4643 R68 B6 B7 C1 C2 baud watchdog 4472 44CE 44D8 4649 A8 A9 400E 46CE 4526 4528 452A 452C".split()
HEAD=["run","source_row","step","tick","observer_pc","field","raw","observation","guest_read_tick","guest_write_tick","producer_pc","sensor_sample_tick"]
def sha(b):return hashlib.sha256(b).hexdigest()
def require(ok,msg):
 if not ok:raise ValueError(msg)
def bind(run,trace,tape):
 require(run in TRACE and sha(trace)==TRACE[run] and sha(tape)==TAPE[run],"run/trace/tape mismatch")
def schema(f):
 if f in STATE:return ("VM_STATE","", "",STATE[f])
 addr=f.removeprefix("R").zfill(4)
 return ("RAM",addr,2 if f in WORDS else 1,"c.mem LE" if f in WORDS else "c.mem byte")
def parse(raw):
 require(b"\0" not in raw,"NUL")
 r=csv.reader(io.StringIO(raw.decode("ascii")),delimiter=";",strict=True)
 require(next(r)==["step","cycles","pc_hex"]+FIELDS,"header")
 prev=(-1,-1)
 for i,row in enumerate(r,1):
  require(len(row)==36,"width")
  n,t=int(row[0]),int(row[1])
  require(n>prev[0] and t>prev[1],"nonmonotonic")
  require(re.fullmatch("[0-9a-fA-F]{1,4}",row[2]) is not None,"PC")
  vals=list(map(int,row[3:]))
  for f,v in zip(FIELDS,vals):
   require(0<=v<=(255 if f in BYTES else 65535 if f in WORDS else 2**32-1),"range "+f)
  yield i,n,t,row[2].upper().zfill(4),vals
  prev=n,t
def interval(a,b):
 require(a["run"]==b["run"] and a["field"]==b["field"],"cross-run/field interval")
 require(a["tick"]<b["tick"],"time ordering")
 if a["raw"]==b["raw"]:return None
 return [a["run"],a["field"],a["source_row"],b["source_row"],a["tick"],b["tick"],a["raw"],b["raw"],a["observer_pc"],b["observer_pc"],"UNKNOWN"]
def main(src,out):
 src=Path(src);out=Path(out);out.mkdir(parents=True,exist_ok=True)
 require(sha(src.read_bytes())==PIN,"archive SHA")
 with zipfile.ZipFile(src) as z:
  require(z.testzip() is None,"CRC")
  hashes={}
  for line in z.read("SHA256SUMS").decode().splitlines():
   h,name=line.split(maxsplit=1);name=name.removeprefix("./")
   require(name not in hashes and sha(z.read(name))==h,"member SHA "+name)
   hashes[name]=h
  require(len(hashes)==30,"member count")
  audit=json.loads(z.read("audit.json"))
  meta={"archive_sha256":PIN,"source":"MVP-ROOT-ADC-ABA-01","source_code_sha256":hashes["bench_bounded.cpp"],"rom_sha256":audit["rom_sha256"],"mask_sha256":audit["mask_sha256"],"runner_sha256":audit["linux_runner_sha256"],"member_hashes_verified":len(hashes),"runs":{}}
  with (out/"fields.csv").open("w",newline="") as f:
   w=csv.writer(f);w.writerow(["field","space","address_hex","width_bytes","observer_expression"])
   for field in FIELDS:w.writerow([field,*schema(field)])
  with (out/"change_intervals.csv").open("w",newline="") as f:
   iw=csv.writer(f);iw.writerow(["run","field","row_before","row_after","tick_before","tick_after","raw_before","raw_after","observer_pc_before","observer_pc_after","actual_write_tick"])
   for run in TRACE:
    raw=z.read(run+"/trace.csv");bind(run,raw,z.read(run+".csv"))
    prev={};changes=0;count=0
    with (out/(run+"_provenance.csv")).open("w",newline="") as of:
     w=csv.writer(of);w.writerow(HEAD)
     for i,n,t,pc,vals in parse(raw):
      for field,v in zip(FIELDS,vals):
       rec=dict(run=run,source_row=i,tick=t,field=field,raw=v,observer_pc=pc)
       w.writerow([run,i,n,t,pc,field,v,"PASSIVE_HOST_SNAPSHOT",*["UNKNOWN"]*4])
       if field in prev:
        it=interval(prev[field],rec)
        if it:iw.writerow(it);changes+=1
       prev[field]=rec
      count=i
    require(count==2250,"row count")
    meta["runs"][run]={"trace_member":run+"/trace.csv","trace_sha256":TRACE[run],"tape_sha256":TAPE[run],"run_kind":"archive_reproduction" if run=="base" else "new_treatment","trace_rows":count,"observations":count*len(FIELDS),"changed_intervals":changes}
  (out/"manifest.json").write_text(json.dumps(meta,indent=2)+"\n")
if __name__=="__main__":
 if len(sys.argv)!=3:raise SystemExit("usage: export.py PINNED.zip OUTPUT_DIR")
 main(*sys.argv[1:])
