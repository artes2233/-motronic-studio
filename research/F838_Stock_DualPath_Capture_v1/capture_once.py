#!/usr/bin/env python3
"""One fixed passive Linux B25 process and compact replayable raw checkpoint."""
import argparse,io,json,platform,resource,secrets,stat,subprocess,tempfile,time,zipfile
from pathlib import Path
from prepare_stock import STOP,DOT49,DOT51,TAPE_FULL,TAPE,sha,need,load
HERE=Path(__file__).resolve().parent
ROM="57302f5be00760fae50a1a4e033a19ba7206b0709201f44d5e21f086f4536822"
MASK="5923ed1baf97bf52dcd9b01f62e9414239412af846ad310ae63c539a473e61b8"
WORKER="d8b262507e5abc7af8b4984692a90bc4ec2f5b3af5445d61e3c40f41b5dd47f1"
OLD="1749bbf8e15dfa9af2c860979c1cd5a8d21674230c00383dcd84c5164c3e980d"
TRACE="4c361c4c87dc0036986bac612bf436ac81d9a59b1ac252e72caf18fe836549af"
STATIC="ede7cce4d9332d14cfc5766a2602cbca62d0b3acb267418b1cec46be3e002300"
TRACE_MEMBER="native_b25/idle_upstream.csv"
PROFILE="B25_7951_F838_STOCK_DOT51_PREFIX_NO_UART"
CAP={"native_steps.csv":3*1024*1024,"native_access.csv":3*1024*1024,"descriptor_census.csv":512*1024,
     "46d0_lifetime.csv":512*1024,"lookup_entries.csv":256*1024,"boundaries.csv":8192,
     "applied_inputs.csv":65536,"summary.txt":4096}
def reg(p,cap,pin=None):
    s=p.lstat();need(stat.S_ISREG(s.st_mode) and s.st_size<=cap,"BOUNDED_REGULAR_FILE:"+p.name)
    if pin is not None:return load(p,cap,pin)
    with p.open("rb") as f:
        b=f.read(cap+1);need(len(b)<=cap,"ROLE_READ_BOUND:"+p.name);return b
def item(b):return {"bytes":len(b),"sha256":sha(b)}
def put(p,b):
    with p.open("xb") as f:f.write(b)
def caps():
    for k,v in ((resource.RLIMIT_CPU,10),(resource.RLIMIT_AS,768*1024*1024),
                (resource.RLIMIT_CORE,0),(resource.RLIMIT_FSIZE,3*1024*1024)):
        resource.setrlimit(k,(v,v))
def canon(o):return (json.dumps(o,sort_keys=True,indent=2,ensure_ascii=True)+"\n").encode("ascii")
def run(a):
    need(platform.system()=="Linux" and platform.machine()=="x86_64","LINUX_X86_64_SCOPE")
    with zipfile.ZipFile(io.BytesIO(load(a.historical,2*1024*1024,OLD))) as z:
        need(z.getinfo(TRACE_MEMBER).file_size==188360 and sha(z.read(TRACE_MEMBER))==TRACE,"EXACT_HISTORICAL_CONTEXT")
    assets={"rom":reg(a.rom,32768,ROM),"mask":reg(a.mask,8192,MASK),"sensor_tape":reg(HERE/"input_tape.csv",9100,TAPE),
            "worker":reg(HERE/"f838_stock_observer",524288,WORKER)}
    a.out.mkdir(exist_ok=False,mode=0o700);dst=a.out.resolve();native=dst/"native"
    with tempfile.TemporaryDirectory(prefix=".private-f838-",dir=dst) as td:
        p=Path(td)
        for n,b in assets.items():put(p/n,b)
        (p/"worker").chmod(0o500)
        t0=time.time_ns();m0=time.monotonic_ns()
        with (dst/"worker.stdout").open("xb") as f:
            with subprocess.Popen([*(str(p/k) for k in ("worker","rom","mask","sensor_tape")),str(native)],
                cwd=p,stdin=subprocess.DEVNULL,stdout=f,stderr=subprocess.STDOUT,
                env={"LANG":"C","LC_ALL":"C"},preexec_fn=caps) as proc:
                pid=proc.pid
                try:code=proc.wait(timeout=25)
                except subprocess.TimeoutExpired:proc.kill();proc.wait();code=124
        t1=time.time_ns();m1=time.monotonic_ns()
        for n,b in assets.items():need(reg(p/n,len(b))==b,"EXACT_PRIVATE_STAGE_POST_CHECK")
    orig={"rom":reg(a.rom,32768,ROM),"mask":reg(a.mask,8192,MASK)}
    for n,b in orig.items():need(b==assets[n],"ORIGINAL_STOCK_IMAGE_POST_CHECK:"+n)
    stdout=reg(dst/"worker.stdout",8192)
    names={p.name for p in native.iterdir()} if native.is_dir() else set()
    need(names<=set(CAP),"UNKNOWN_NATIVE_OUTPUT_ROLE")
    blobs={n:reg(native/n,CAP[n]) for n in sorted(names)}
    terminal=None
    if code in (0,3):
        need(names==set(CAP) and blobs["summary.txt"]==stdout,"EXACT_NATIVE_TERMINAL_STDOUT")
        terminal=dict(x.split("=",1) for x in stdout.decode("ascii").split())
    o={"schema":"motronic405-f838-stock-passive-receipt.v1","profile":PROFILE,
       "mode_at_capture":"FRESH_STOCK_VM_READ_ONLY","one_process":True,"pid":pid,"exit_code":code,
       "run_id":"f838run-"+secrets.token_hex(16),"launch_nonce":secrets.token_hex(24),
       "started_ns":t0,"finished_ns":t1,"elapsed_monotonic_ns":m1-m0,
       "source_identity":{"historical_idle_zip":OLD,"historical_b25_member":TRACE_MEMBER,"historical_b25_member_sha256":TRACE,
                          "static_dual_reference_zip":STATIC,"DOT49":DOT49,"DOT51":DOT51,"full_dot51_tape_sha256":TAPE_FULL},
       "input_identity":{n:item(b) for n,b in assets.items()},
       "originals_after":{n:item(b) for n,b in orig.items()},"capture_members":{n:item(b) for n,b in blobs.items()},
       "stdout":item(stdout),"terminal":terminal,
       "scope":{"read_only_stock_model":True,"only_fixed_sensor_prefix":True,
                "read_substitution":False,"physical_hardware":False,"external_transport":False,"forced_guest_state":False}}
    r=canon(o);put(dst/"receipt.json",r)
    print(sha(r),o["run_id"],code);print(stdout.decode("ascii","replace"),end="")
    return dst,o,r,stdout,blobs
def pack(a,dst,r,o,stdout,blobs):
    f={"receipt.json":r,"worker.stdout":stdout,**{"native/"+n:b for n,b in blobs.items()}}
    for n,k in (("f838_stock_observer",524288),("prepare_stock.py",8192),("f838_stock.cpp",20000),
                ("source_pins.txt",4096),("input_tape.csv",9100),("capture_once.py",15000)):
        f[n]=reg(HERE/n,k)
    f["README_RU.md"]=(f"""# M15 raw capture: штатная виртуальная B25

Один пассивный процесс модели, точный ранний сенсорный префикс DOT51; старый диагностический harness не выполнялся.
Run {o["run_id"]}; квитанция {sha(r)}; exit {o["exit_code"]}. Это первичный архив, не итоговое заключение.
Сырой поток native содержит отдельные данные регистров/операндов, входы, глобальный census дескрипторов и жизни 46D0.
Проверяются два разных дескриптора одного указателя, но отсутствие доступа относится только к этому запуску.
Никакой замены прочитанного байта, записи или экспорта образа, физического блока или транспорта. Открытие ZIP не запускает VM.
""").encode("utf-8")
    f["SHA256SUMS.txt"]="".join(f"{sha(b)}  {n}\n" for n,b in sorted(f.items())).encode()
    with zipfile.ZipFile(a.zip,"x",compression=zipfile.ZIP_DEFLATED,compresslevel=9) as z:
        for n,b in sorted(f.items()):
            i=zipfile.ZipInfo(n,(2026,12,17,0,0,0));i.create_system=3
            i.external_attr=(0o100755 if n=="f838_stock_observer" else 0o100644)<<16
            z.writestr(i,b,compress_type=zipfile.ZIP_DEFLATED,compresslevel=9)
    with zipfile.ZipFile(a.zip) as z:
        need(z.testzip() is None and {n:z.read(n) for n in z.namelist()}==f,"CLEAN_ARCHIVE_REOPEN")
    print(sha(a.zip.read_bytes()),a.zip,a.zip.stat().st_size,len(f))
if __name__=="__main__":
    p=argparse.ArgumentParser()
    for n in ("rom","mask","historical","out","zip"):p.add_argument(n,type=Path)
    a=p.parse_args()
    dst,o,r,out,blobs=run(a)
    pack(a,dst,r,o,out,blobs)
