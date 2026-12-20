"""Independent verification of exported rows against original CSV bytes."""
import csv,hashlib,itertools,json,sys,zipfile
from pathlib import Path
import export
def sha(b):return hashlib.sha256(b).hexdigest()
def check(b,s):
 if not b:raise AssertionError(s)
def fail(fn):
 try:fn()
 except ValueError:return
 raise AssertionError("negative case was accepted")
def main(src,out):
 out=Path(out);m=json.loads((out/"manifest.json").read_text())
 counts={};expected=[];examples={};pairs={}
 with (out/"fields.csv").open(newline="") as f:
  schema={r["field"]:r for r in csv.DictReader(f)}
 check(len(schema)==33,"schema size")
 with zipfile.ZipFile(src) as z:
  # Read the actual producer source, independently derive width from r()/w().
  import re
  cpp=z.read("bench_bounded.cpp").decode()
  fragment=cpp.split("for(auto a:{r(0xd2)",1)[1].split("})trace",1)[0]
  ops=re.findall(r"([rw])\(0x([0-9a-f]+)\)", "r(0xd2)"+fragment)
  expected_ram={addr.upper().zfill(4):"1" if op=="r" else "2" for op,addr in ops}
  actual_ram={r["address_hex"]:r["width_bytes"] for r in schema.values() if r["space"]=="RAM"}
  check(actual_ram==expected_ram and len(actual_ram)==30,"source width/address mapping")
  check({f for f,r in schema.items() if r["space"]=="VM_STATE"}=={"timer2","baud","watchdog"},"VM state scope")
  for run in ("base","aba"):
   raw=z.read(run+"/trace.csv")
   check(sha(raw)==m["runs"][run]["trace_sha256"],"trace hash")
   check(sha(z.read(run+".csv"))==m["runs"][run]["tape_sha256"],"tape hash")
   lines=raw.decode("ascii").splitlines()
   header=lines[0].split(";")
   prior=None;count=0;changes=0;first=None
   with (out/(run+"_provenance.csv")).open(newline="") as f:
    reader=csv.DictReader(f)
    for i,line in enumerate(lines[1:],1):
     cols=line.split(";");row=dict(zip(header,cols))
     for field in header[3:]:
      got=next(reader)
      want=dict(run=run,source_row=str(i),step=row["step"],tick=row["cycles"],observer_pc=row["pc_hex"].upper().zfill(4),field=field,raw=row[field],observation="PASSIVE_HOST_SNAPSHOT",guest_read_tick="UNKNOWN",guest_write_tick="UNKNOWN",producer_pc="UNKNOWN",sensor_sample_tick="UNKNOWN")
      check(got==want,("observation",run,i,field))
      count+=1
      if prior and prior[field]!=row[field]:
       expected.append([run,field,str(i-1),str(i),prior["cycles"],row["cycles"],prior[field],row[field],prior["pc_hex"].upper().zfill(4),row["pc_hex"].upper().zfill(4),"UNKNOWN"])
       changes+=1
     if first is None:first=row
     prior=row
    check(next(reader,None) is None,"extra rows")
   counts[run]={"rows":len(lines)-1,"observations":count,"intervals":changes}
   check(count==m["runs"][run]["observations"] and changes==m["runs"][run]["changed_intervals"],"counts")
   examples[run]={"first":first,"last":prior}
   pairs[run]=[dict(zip(header,l.split(";"))) for l in lines[1:]]
  with (out/"change_intervals.csv").open(newline="") as f:
   r=csv.reader(f);next(r)
   for i,(a,b) in enumerate(itertools.zip_longest(r,expected),1):check(a==b,("interval",i))
  negative={}
  for name,run,t_run,s_run in [("swap_trace","base","aba","base"),("swap_tape","base","base","aba"),("swap_both","aba","base","base")]:
   fail(lambda:export.bind(run,z.read(t_run+"/trace.csv"),z.read(s_run+".csv")));negative[name]="REJECTED"
  # Same initial RAW/PC/tick across runs is not proof of identity.
  f="44D8"
  a,b=examples["base"]["first"],examples["aba"]["first"]
  check((a["cycles"],a["pc_hex"],a[f])==(b["cycles"],b["pc_hex"],b[f]),"equal prefix witness")
  def rec(run,row,i,field):
   return dict(run=run,field=field,source_row=i,tick=int(row["cycles"]),raw=int(row[field]),observer_pc=row["pc_hex"])
  fail(lambda:export.interval(rec("base",a,1,f),rec("aba",pairs["aba"][1],2,f)));negative["cross_run_interval_equal_prefix"]="REJECTED"
  fail(lambda:export.interval(rec("base",a,1,f),rec("aba",examples["aba"]["last"],2250,f)));negative["cross_run_interval_different_raw"]="REJECTED"
  fail(lambda:export.interval(rec("base",a,1,f),rec("base",pairs["base"][1],2,"457C")));negative["cross_field_interval"]="REJECTED"
  fail(lambda:export.interval(rec("base",pairs["base"][1],2,f),rec("base",a,1,f)));negative["reverse_tick"]="REJECTED"
  fail(lambda:list(export.parse(z.read("base/trace.csv").replace(b"2080",b"\0",1))));negative["nul_trace"]="REJECTED"
  fail(lambda:list(export.parse(z.read("base/trace.csv").replace(b"0;0;2080",b"0;0;Z",1))));negative["bad_pc"]="REJECTED"
  n_equal=0
  for a,b in zip(pairs["base"],pairs["aba"]):
   if a!=b:break
   n_equal+=1
  mismatch=next((i+1,int(a["cycles"]),int(b["cycles"])) for i,(a,b) in enumerate(zip(pairs["base"],pairs["aba"])) if a["cycles"]!=b["cycles"])
  report={"status":"PASS","counts":counts,"total_intervals":len(expected),"negative":negative,"identical_prefix_rows":n_equal,"first_ordinal_tick_mismatch":mismatch,"final":{r:{k:examples[r]["last"][k] for k in ["cycles","pc_hex","457C","R8C","44D0","44CE","44D8","4472"]} for r in examples}}
  (out/"verification.json").write_text(json.dumps(report,indent=2)+"\n")
  print(json.dumps(report,indent=2))
if __name__=="__main__":main(*sys.argv[1:])
