"""Run the exact fixed F13A B25 proof (one matched stock A, one private-read B)."""
from pathlib import Path
from datetime import datetime,timezone
import argparse,csv,hashlib,io,json,platform,resource,secrets,stat,subprocess,tempfile,time,zipfile
from prepare import M10,DOT49,LOAD,TAPE,ARCHIVE_RECEIPT
HERE=Path(__file__).resolve().parent
STOP=18470019
PINS={"rom":"57302f5be00760fae50a1a4e033a19ba7206b0709201f44d5e21f086f4536822",
      "mask":"5923ed1baf97bf52dcd9b01f62e9414239412af846ad310ae63c539a473e61b8",
      "worker":"5f2fdb5d9f4f88c61f2da62f46851bfeff06d6f6abcbdaa6928d81e58d75827a",
      "tape":TAPE,"dot49_archive":DOT49,"load_archive":LOAD,"m10_archive":M10,
      "m10_detached_receipt":ARCHIVE_RECEIPT}
M10_ROLES={"native_access.csv","native_steps.csv","natural_calls.csv","axis_publications.csv","adc_applied.csv","summary.txt"}
VIEWS={"view_events.csv","view_reads.csv","next_call_access.csv","next_call_steps.csv"}
ROLES=M10_ROLES|VIEWS
CAP=2*1024*1024
def expect(x,msg):
    if not x:raise ValueError(msg)
def sha(x):return hashlib.sha256(x).hexdigest()
def canon(o):return (json.dumps(o,sort_keys=True,separators=(",",":"))+"\n").encode()
def read(p,cap,h=None,n=None):
    with Path(p).open("rb") as f:b=f.read(cap+1)
    expect(len(b)<=cap and (h is None or sha(b)==h) and (n is None or len(b)==n),
           "PIN_OR_SIZE:"+Path(p).name)
    return b
def entry(b):return {"bytes":len(b),"sha256":sha(b)}
def save(p,b):
    with p.open("xb") as f:f.write(b)
def rows(b):
    q=csv.DictReader(io.StringIO(b.decode("ascii")),delimiter=";")
    r=list(q)
    expect(q.fieldnames and len(q.fieldnames)==len(set(q.fieldnames)) and all(None not in x and
           None not in x.values() for x in r),"CSV_SHAPE")
    return r
def m10_archived_A(p):
    with zipfile.ZipFile(io.BytesIO(read(p,256*1024,PINS["m10_archive"]))) as z:
        rec=z.read("capture/receipt.json")
        expect(sha(rec)==ARCHIVE_RECEIPT,"M10_ARCHIVAL_RECEIPT_PIN")
        data=json.loads(rec)
        expect(data["process_exit"]==0 and data["rom_profile"]=="B25_7951_ONLY" and
              data["scope"]=="STOCK_SENSOR_INPUTS_READ_ONLY_VM_NO_UART_CLIENT" and
              {k:data["inputs_sha256"][k] for k in ("rom","mask","tape")}=={k:PINS[k] for k in ("rom","mask","tape")}
              and set(data["member_inventory"])==M10_ROLES,"M10_ARCHIVED_SCOPE")
        captured={n:z.read("capture/native/"+n) for n in M10_ROLES}
        expect({n:entry(b) for n,b in captured.items()}==data["member_inventory"],"M10_ARCHIVED_NATIVE_PIN")
    return data,captured
def verify_A(files,archive):
    _,old=archive
    unchanged=M10_ROLES-{"summary.txt"}
    expect(all(files[n]==old[n] for n in unchanged),"M11_STOCK_A_M10_NATIVE_CONTENT_DRIFT")
    before=dict(x.split("=",1) for x in old["summary.txt"].decode("ascii").split())
    now=dict(x.split("=",1) for x in files["summary.txt"].decode("ascii").split())
    expect({k:now[k] for k in before}==before and now["mode"]=="stock" and now["view_events"]=="0" and now["view_reads"]=="0",
           "M11_STOCK_A_M10_TERMINAL_DRIFT")
    expect(not rows(files["view_reads.csv"]) and not rows(files["view_events.csv"]),"STOCK_A_HAD_VIEW")
    native=rows(files["native_access.csv"])
    selected=[x for x in native if x["kind"]=="R" and x["cpu_addr"]=="f13a"]
    expect([(x["seq"],x["pc"],x["tick"],x["step"],x["value_raw"]) for x in selected]==
           [("543","3703","18313652","1375100","129"),("570","3710","18313780","1375105","129")],
           "M11_EXACT_STOCK_A_READS_REQUIRED")
    return sorted(unchanged)
def limits():
    for k,n in ((resource.RLIMIT_CPU,12),(resource.RLIMIT_AS,768*1024*1024),(resource.RLIMIT_FSIZE,CAP),
                (resource.RLIMIT_CORE,0)):
        resource.setrlimit(k,(n,n))
def execute(stage,output,k,mode):
    native=output/k
    log=output/(k+".stdout")
    nonce=secrets.token_hex(24)
    t0=time.monotonic_ns()
    start=datetime.now(timezone.utc).isoformat()
    with log.open("xb") as f:
        with subprocess.Popen([*(str(stage/x) for x in ("worker","rom","mask","tape")),str(native),mode],
             cwd=stage,env={"LANG":"C","LC_ALL":"C"},stdin=subprocess.DEVNULL,stdout=f,stderr=subprocess.STDOUT,
             preexec_fn=limits,start_new_session=True,close_fds=True) as p:
            pid=p.pid
            try:code=p.wait(timeout=16)
            except subprocess.TimeoutExpired:
                p.kill();p.wait();raise
    finish=datetime.now(timezone.utc).isoformat();t1=time.monotonic_ns()
    expect(code==0,"NATIVE_FAILED_"+k+":"+read(log,8192).decode(errors="replace"))
    expect({f.name for f in native.iterdir()}==ROLES and
           all(stat.S_ISREG(f.lstat().st_mode) for f in native.iterdir()),"NATIVE_ROLES")
    files={n:read(native/n,CAP) for n in ROLES}
    s=read(log,8192)
    expect(s==files["summary.txt"] and sum(map(len,files.values()))<=4*1024*1024,"NATIVE_STDOUT_OR_CAPTURE_LIMIT")
    for key,n,m in (("worker",CAP,None),("rom",32768,32768),("mask",8192,8192),("tape",98573,98573)):
        read(stage/key,n,PINS[key],m)
    return {"case":k,"mode":mode,"launcher_nonce":nonce,"run_id":"f13a-"+k.lower()+"-"+nonce,
           "pid_observed":pid,"exit_code":code,"started_utc":start,"finished_utc":finish,"mono_start_ns":t0,
           "mono_end_ns":t1,"stdout":entry(s),"members":{n:entry(b) for n,b in files.items()}},files
def main():
    p=argparse.ArgumentParser(description=__doc__)
    for k in ("rom","mask","m10","out"):p.add_argument("--"+k,type=Path,required=True)
    a=p.parse_args()
    expect(platform.system()=="Linux" and platform.machine()=="x86_64","Linux x86-64 only")
    controls=m10_archived_A(a.m10)
    orig={"rom":(a.rom,32768,32768),"mask":(a.mask,8192,8192),"worker":(HERE/"f13a_observer",CAP,None),
          "tape":(HERE/"input_tape.csv",98573,98573)}
    output=a.out.resolve();output.mkdir(exist_ok=False)
    with tempfile.TemporaryDirectory(prefix="b25-f13a-qualification-") as t:
        stage=Path(t).resolve()
        for k,(path,size,n) in orig.items():
            b=read(path,size,PINS[k],n)
            save(stage/k,b);(stage/k).chmod(0o500 if k=="worker" else 0o400)
        expect((stage/"tape").read_bytes().count(b"\n")==6014,"EXACT_STIMULUS_ROWS")
        ra,A=execute(stage,output,"A","stock")
        a_native_parity=verify_A(A,controls)
        rb,B=execute(stage,output,"B","f13a_fixed_view")
        for k,(path,size,n) in orig.items():read(path,size,PINS[k],n);read(stage/k,size,PINS[k],n)
    expect(all(ra[k]!=rb[k] for k in ("pid_observed","run_id","launcher_nonce")) and
           ra["mono_end_ns"]<=rb["mono_start_ns"],"DISTINCT_PROCESS_LAUNCHES")
    rec={"schema":"motronic405-f13a-private-view-qualification-process.v1",
      "scope":"EXACT_B25_SENSOR_ONLY_PRIVATE_DATA_READ_VIEW","recipe":"F0FC_F13A_CD33_D2_97_READ_VIEW_V1",
      "mode_profiles":["stock","f13a_fixed_view"],"original_input_pins":PINS,"requested_model_tick":STOP,
      "input_events":6014,"m10_same_native_members_for_fresh_A":a_native_parity,
      "m10_summary_original_fields_equal_for_A":True,"fresh_A_gate_checked_before_B":True,
      "after_final_source_pin_recheck":True,"physical_ecu":False,"uart_client":False,"guest_writer":False,
      "permitted_write":False,"runs":[ra,rb]}
    blob=canon(rec);save(output/"receipt.json",blob)
    print("DETACHED_RECEIPT",sha(blob))
    print(A["summary.txt"].decode("ascii"),end="")
    print(B["summary.txt"].decode("ascii"),end="")
if __name__=="__main__":main()
