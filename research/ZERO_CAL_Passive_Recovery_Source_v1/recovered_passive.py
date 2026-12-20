#!/usr/bin/env python3
"""Separate, fixed-scenario passive experiment. No existing station is invoked or modified."""
from pathlib import Path
from collections import defaultdict
import argparse
import csv
import hashlib
import io
import json
import os
import resource
import stat
import subprocess
import sys
import uuid
import zipfile

STAGE=Path(__file__).resolve().parent
PINS={
 "stock":"57302f5be00760fae50a1a4e033a19ba7206b0709201f44d5e21f086f4536822",
 "mask.bin":"5923ed1baf97bf52dcd9b01f62e9414239412af846ad310ae63c539a473e61b8",
 "research_vm.cpp":"aa6986b493402e89ceab393d6d633d06d3210f700293b50397a9d6e2f3985b35",
 "core58.inc":"9b187a44bfdc9a9ef85ead280b9c55b713756470071bd056a277cbcff9e7c963",
 "board.inc":"43dccd6ef6a438e6463002542cb2c17f35a0d325111331a8c3b0534151f07a9b",
 "guard_offline.py":"32fe6322fa9334ad9fe117cab1f721e75191071da6f940bd2184fd3ff50b0db3",
 "workbench_matrix_zip":"b23f7b7919959330cc9d405a494cbde6deb833bc4cdbed1756d0b7a12882528a",
 "archived_reference_zip":"0999059cb2d081247a5c3fbdf0a5fa476a98fbd53914798461feb43e6b2964aa",
 "model_input.csv":"84637dd27da34ff1514401c59f7ff20b584afc1c2a0c75d4ae61e43c3c2cb9f3",
 "scenario_contract.json":"946d7207d353e8e9f6b26d64e89420969e4b7317364f67055d425ff04e215616",
 "worker":"5762f83eef554f186536fab8e9c5e24a222806c577a1178520018fcf73da68e2",
 "archived_stock_stdout":"bfb0bb4b57dd02d29be92f04c020d072ac2ffe358e919b35c30c8ef8bbe43172",
}
PROFILES={
 "B25":("7951.bin",PINS["stock"]),
 "ZERO_CAL_14400":("7951_B25_DUAL_KLINE_BOOTWIN_ZERO_CAL.bin","f0ddb26d396827a4e8e8911abcc824057a2149f74b69284499ce6bb1d63f88fb"),
 "ZERO_CAL_2400":("7951_B25_DUAL_KLINE_BOOTWIN_ZERO_CAL_2400.bin","e62e9639cb24aa6c75d82a887851bebdf4169a388ce93aae2631c212c6382184"),
}
ENV={"PATH":"/usr/bin:/bin","LC_ALL":"C","PYTHONDONTWRITEBYTECODE":"1"}
BWRAP=("/usr/bin/bwrap","--unshare-pid","--unshare-ipc","--unshare-uts","--die-with-parent",
 "--new-session","--cap-drop","ALL","--clearenv",
 "--ro-bind","/usr","/usr","--symlink","usr/bin","/bin","--symlink","usr/lib","/lib",
 "--symlink","usr/lib64","/lib64","--tmpfs","/tmp","--dir","/dev","--proc","/proc")
FIELDS={
 "APPLIED":"slot scheduled_tick applied_tick rpm_milli crank_halfslot_ticks adc0_maf adc2_tps adc3_ubatt adc6_o2 mux0_iat mux1_raw".split(),
 "SAMPLE":"slot tick_model instructions crank_edges cam_edges W4472_RAW16 CD_RAW8 CB_RAW8 D2_RAW8 AE_RAW8 W457C_RAW16 R8C_RAW16 W44D8_RAW16 B6_RAW8 R4006_RAW8 software_resets watchdog hsi_dropped uart_collision uart_overrun".split(),
 "BOARD":"ack_tick_model length payload_hex".split(),
 "TX":"tick_model cpu_pc byte_u8 uart_control_raw uart_divisor_raw deadline_tick".split(),
}
END_FIELDS="tick applied retired software_resets watchdog hsi_dropped uart_collision uart_overrun reset_pc uart_transmitted board_frames image_immutable".split()
def sha(x):return hashlib.sha256(x).hexdigest()
def jsonstr(x):return json.dumps(x,sort_keys=True,ensure_ascii=False,indent=2)+"\n"
def need(ok,why):
    if not ok: raise ValueError(why)
def log(x):print(json.dumps(x,sort_keys=True),flush=True)
def take(p,digest=None,length=None,cap=20<<20):
    fd=os.open(p,os.O_RDONLY|os.O_CLOEXEC|os.O_NOFOLLOW|os.O_NONBLOCK)
    with os.fdopen(fd,"rb") as f:
        s=os.fstat(f.fileno())
        need(stat.S_ISREG(s.st_mode) and 0<=s.st_size<=cap and (length is None or s.st_size==length),"INPUT_SIZE:"+p.name)
        d=f.read(cap+1)
    need(len(d)==s.st_size and (digest is None or sha(d)==digest),"INPUT_SHA:"+p.name)
    return d
def write(p,d,mode=0o400):
    if isinstance(d,str):d=d.encode("utf-8")
    with p.open("xb") as f:f.write(d)
    p.chmod(mode)
def jsonget(p):
    return json.loads(take(p))
def csvbytes(header,rows):
    f=io.StringIO(newline="")
    w=csv.writer(f,lineterminator="\n"); w.writerow(header);w.writerows(rows)
    return f.getvalue().encode("ascii")
def open_zip(raw):
    z=zipfile.ZipFile(io.BytesIO(raw))
    need(len(z.namelist())==len(set(z.namelist())) and z.testzip() is None,"REFERENCE_ZIP_CRC")
    return z
def limits():
    resource.setrlimit(resource.RLIMIT_CORE,(0,0))
    resource.setrlimit(resource.RLIMIT_AS,(640<<20,640<<20))
    resource.setrlimit(resource.RLIMIT_CPU,(42,42))
    resource.setrlimit(resource.RLIMIT_FSIZE,(16<<20,16<<20))
def launch(case,out,more,allow_build_output=False):
    need(not out.exists(),"NEW_RESULT_DIRECTORY_REQUIRED")
    out.mkdir(mode=0o700)
    cmd=list(BWRAP)+["--ro-bind",str(case),"/case"]
    if allow_build_output:cmd += ["--bind",str(out),"/out"]
    cmd+=["--chdir","/case","/usr/bin/python3","-I","-B","/case/guard_offline.py",*more]
    with (out/"stdout.log").open("xb") as so,(out/"stderr.log").open("xb") as se:
        try:
            return subprocess.run(cmd,env=ENV,input=b"",stdout=so,stderr=se,close_fds=True,
                                  timeout=60,preexec_fn=limits,check=False).returncode
        except subprocess.TimeoutExpired:
            return -1001
def load_reference(project):
    stock=take(project/"stock25/b25/7951.bin",PINS["stock"],32768)
    core={}
    with open_zip(take(project/"Motronic_405_Workbench_Engine_Mode_Matrix_v1.zip",PINS["workbench_matrix_zip"])) as m:
        for n in ("core58.inc","board.inc","guard_offline.py","mask.bin"):
            d=m.read("tools/r3/"+n)
            need(sha(d)==PINS[n],"MATRIX_MEMBER_PIN:"+n)
            core[n]=d
        need(m.read("tools/r3/7951.bin")==stock,"STOCK_BYTE_REFERENCE")
    core["research_vm.cpp"]=take(project/"aligned_b25_research_v1/research_vm.cpp",PINS["research_vm.cpp"])
    with open_zip(take(project/"Motronic_405_Research_Passive_Three_ROMs_Logs_v1.zip",PINS["archived_reference_zip"])) as a:
        for n in ("model_input.csv","scenario_contract.json"):
            d=a.read("run_A/"+n)
            need(d==a.read("run_B/"+n) and d==take(project/"aligned_b25_research_v1"/n,PINS[n]),"SCHEDULE_REFERENCE")
            core[n]=d
        logs=[a.read("run_"+x+"/B25_stock/stdout.log") for x in ("A","B")]
        need(logs[0]==logs[1] and sha(logs[0])==PINS["archived_stock_stdout"],"EXACT_STOCK_ARCHIVE")
        r=json.loads(a.read("run_A/B25_stock/receipt.json"))
        need(r["admitted_worker_sha256"]==PINS["worker"],"ARCHIVED_WORKER_PIN")
        for kind,name in (("APPLIED","actual_inputs.csv"),("SAMPLE","ecu_numeric_windows.csv")):
            s=a.read("run_A/B25_stock/"+name)
            ar=list(csv.reader(io.StringIO(s.decode("ascii"))))
            need(ar[0]==FIELDS[kind] and len(ar)==73,"ARCHIVE_FIELD_COUNT")
            oldrows=ar[1:]
            direct=[x[1:] for x in csv.reader(io.StringIO(logs[0].decode("ascii"))) if x[0]==kind]
            need(oldrows==direct,"INDEPENDENT_ARCHIVE_CSV_AND_NATIVE_LOG_AGREE")
    return core,stock,logs[0]
def parse(d):
    need(0<len(d)<8<<20,"BOUNDED_NATIVE_LOG")
    rows=defaultdict(list)
    ev=list(csv.reader(io.StringIO(d.decode("ascii")),strict=True))
    need(ev[0]==["BEGIN","0","8320"] and ev[-1][0]=="END" and len(ev[-1])==14,"NATIVE_BEGIN_END_REQUIRED")
    for row in ev[1:-1]:
        need(row and row[0] in FIELDS and len(row)==1+len(FIELDS[row[0]]),"NATIVE_ROW_TYPE_OR_FIELDS")
        if row[0]=="BOARD":
            need(int(row[2]) in (5,9) and len(bytes.fromhex(row[3]))==int(row[2]),"BOARD_FRAME_FORMAT")
        rows[row[0]].append(row[1:])
    end=dict(zip(END_FIELDS,map(int,ev[-1][2:]),strict=True))
    end["reason"]=ev[-1][1]
    need(end["applied"]==len(rows["APPLIED"]) and end["board_frames"]==len(rows["BOARD"]) and
         end["uart_transmitted"]==len(rows["TX"]) and end["image_immutable"]==1,"NATIVE_TERMINAL_COUNTERS")
    need([int(x[0]) for x in rows["SAMPLE"]]==list(range(len(rows["SAMPLE"]))),"NATIVE_ORDERED_SAMPLE_SLOTS")
    for r in rows["SAMPLE"]:
        tick=int(r[1]); nominal=2_000_000*(int(r[0])+1)
        need(nominal<=tick<=nominal+512,"SAMPLE_TICK_OUTSIDE_SLOT")
    return rows,end
def is_complete(rc,end,rows):
    return rc==0 and end["reason"]=="COMPLETE_SCHEDULE" and len(rows["APPLIED"])==len(rows["SAMPLE"])==72 and not any(
           end[x] for x in ("software_resets","watchdog","hsi_dropped","uart_collision","uart_overrun"))
def build_native(src,prefix="",extra_cpp=None):
    cd=STAGE/(prefix+"build_case")
    cd.mkdir(mode=0o700)
    for x in ("research_vm.cpp","core58.inc","board.inc","guard_offline.py"):
        write(cd/x,extra_cpp if x=="research_vm.cpp" and extra_cpp is not None else src[x])
    out=STAGE/(prefix+"build")
    rc=launch(cd,out,["/usr/bin/g++","-std=c++17","-O2","-fwrapv","/case/research_vm.cpp","-o","/out/worker"],allow_build_output=True)
    if rc!=0:
        txt=take(out/"stderr.log",cap=2<<20).decode("utf-8","replace").strip().splitlines()
        log({"stage":"build","exit_code":rc,"stderr_tail":txt[-8:]})
        raise ValueError("SEALED_BUILD_REFUSED_NO_GUEST")
    worker=take(out/"worker",None if extra_cpp is not None else PINS["worker"],cap=2<<20)
    log({"stage":"build","result":"WORKER_VERIFIED" if extra_cpp is None else "OBS_WORKER_BUILT",
         "native_worker_sha256":sha(worker),"guest_started":False})
    return worker
def attestation(out,case,nonce,rom_h,worker_h):
    loglines=take(out/"stderr.log",cap=10<<20).splitlines()
    found=[z.split(b",",1)[1] for z in loglines if z.startswith(b"ISOLATION_JSON,")]
    need(len(found)==1,"ISOLATION_ATTESTATION_MISSING")
    a=json.loads(found[0])
    need(a["run_id"]==nonce and a["case"]==case and a["rom_sha256"]==rom_h and
         a["mask_sha256"]==PINS["mask.bin"] and a["input_tape_sha256"]==PINS["model_input.csv"] and
         a["native_worker_sha256"]==worker_h and a["host_client_bytes"]==0 and a["seccomp_mode"]==2 and
         a["network_creation_blocked"]=={n:"EPERM" for n in ("AF_INET","AF_INET6","AF_UNIX","socketpair")} and
         a["native_exec"]=="same_process_already_guarded" and a["exposed_device_nodes"]==[],"ISOLATION_ATTESTATION_MISMATCH")
    return a,loglines
def run_case(src,worker,tag,rom,rom_h):
    # Explicit per-case admission for the two user-supplied versions and the exact stock control.
    need(len(rom)==32768 and sha(rom)==rom_h,"EXPERIMENT_EXACT_CASE_ROM_PIN")
    case=STAGE/("files_"+tag); case.mkdir(mode=0o700)
    wrapper=take(STAGE/"attest.py")
    binds={"rom.bin":rom,"mask.bin":src["mask.bin"],"model_input.csv":src["model_input.csv"],"worker":worker,
           "guard_offline.py":src["guard_offline.py"],"attest.py":wrapper}
    for n,d in binds.items():
        write(case/n,d,0o500 if n=="worker" else 0o400)
    namespaces={x:os.readlink("/proc/self/ns/"+x) for x in ("mnt","pid","ipc","uts")}
    out=STAGE/tag
    token=uuid.uuid4().hex
    rc=launch(case,out,["/usr/bin/python3","-I","-B","/case/attest.py",tag,token,rom_h,PINS["mask.bin"],
                        PINS["model_input.csv"],sha(worker),json.dumps(namespaces,separators=(",",":"))])
    err=take(out/"stderr.log",cap=10<<20)
    if not any(z.startswith(b"ISOLATION_JSON,") for z in err.splitlines()):
        log({"stage":"isolation","case":tag,"exit_code":rc,"stderr_tail":err.decode("utf-8","replace").splitlines()[-10:]})
        raise ValueError("PASSIVE_ISOLATION_NOT_PROVED")
    a,lines=attestation(out,tag,token,rom_h,sha(worker))
    for n,d in binds.items():
        need(take(case/n)==d,"POST_RUN_CASE_IMMUTABILITY:"+n)
    raw=take(out/"stdout.log",cap=8<<20)
    write(out/"isolation.json",jsonstr(a))
    rows,end=parse(raw)
    for kind,label in (("APPLIED","actual_inputs.csv"),("SAMPLE","cpu_samples.csv"),("TX","virtual_uart_tx.csv"),("BOARD","internal_board_frames.csv")):
        write(out/label,csvbytes(FIELDS[kind],rows[kind]))
    return out,raw,rows,end,rc,a,lines
def emit_run_receipt(case,raw,rows,end,rc,a,extra=None):
    report={"schema":"motronic405.passive_recovery_case.v1","boot_qualification":"NATIVE_BEGIN_OBSERVED",
            "scope":"SIMULATED_ECU_ONLY_NO_EXTERNAL_INTERFACE","exit_code":rc,"terminal":end,"profile":case.name,
            "run_id":a["run_id"],"rom_sha256":a["rom_sha256"],"mask_sha256":a["mask_sha256"],"isolation_sha256":sha(take(case/"isolation.json")),
            "native_worker_sha256":a["native_worker_sha256"],"input_tape_sha256":a["input_tape_sha256"],
            "native_stdout_sha256":sha(raw),"actual_input_sha256":sha(take(case/"actual_inputs.csv")),
            "host_client_bytes":0,"physical_device_opened":False,"native_image_modified":False,"sample_count":len(rows["SAMPLE"]),
            "model_clock_hz":8_000_000,
            "classification":"COMPLETE_MODEL" if is_complete(rc,end,rows) else "NATIVE_INCOMPLETE_OR_FAULT"}
    if extra:report.update(extra)
    write(case/"receipt.json",jsonstr(report))
    return report
def sample_dict(x):
    return dict(zip(FIELDS["SAMPLE"],map(int,x),strict=True))
def stock_test(project):
    src,stock,old=load_reference(project)
    worker=build_native(src)
    out,raw,rows,end,rc,a,_=run_case(src,worker,"B25",stock,PINS["stock"])
    old_rows,old_end=parse(old)
    matched=raw==old and is_complete(rc,end,rows) and rows["APPLIED"]==old_rows["APPLIED"] and end==old_end
    rec=emit_run_receipt(out,raw,rows,end,rc,a,{"archive_reference_stdout_sha256":PINS["archived_stock_stdout"],
        "archived_stdout_bytes_exact":raw==old,"stock_control_qualified":matched})
    need(matched,"STOCK_HISTORICAL_CONTROL_MISMATCH")
    s=sample_dict(rows["SAMPLE"][46])
    need(s["slot"]==46 and s["tick_model"]==94_000_002 and s["W44D8_RAW16"]==3061,"STOCK_SLOT46_CONTROL")
    write(STAGE/"stock_gate.json",jsonstr({"qualified":True,"stock_run_id":a["run_id"],"receipt_sha256":sha(take(out/"receipt.json")),
      "attestor_source_sha256":sha(take(STAGE/"attest.py")),"native_worker_sha256":sha(worker),
      "exact_stock_stdout_sha256":sha(raw),"recorded_sample_46":s}))
    log({"stage":"B25","result":"QUALIFIED_BYTE_IDENTICAL","stock_run_id":rec["run_id"],"slot46":s,"terminal":end,
         "native_stdout_sha256":sha(raw),"isolation_sha256":rec["isolation_sha256"]})
def load_stock_gate(project):
    src,stock,old=load_reference(project)
    worker=take(STAGE/"build"/"worker",PINS["worker"],cap=2<<20)
    g=jsonget(STAGE/"stock_gate.json")
    b=STAGE/"B25"
    raw=take(b/"stdout.log",PINS["archived_stock_stdout"])
    r=jsonget(b/"receipt.json")
    a,_=attestation(b,"B25",r["run_id"],PINS["stock"],PINS["worker"])
    rows,end=parse(raw)
    need(g["qualified"] is True and r["stock_control_qualified"] is True and g["stock_run_id"]==a["run_id"] and raw==old and
         r["archive_reference_stdout_sha256"]==PINS["archived_stock_stdout"] and sha(take(b/"receipt.json"))==g["receipt_sha256"] and
         sha(take(STAGE/"attest.py"))==g["attestor_source_sha256"] and sha(worker)==g["native_worker_sha256"] and
         sha(take(b/"isolation.json"))==r["isolation_sha256"] and is_complete(r["exit_code"],end,rows),"B25_GATE_UNQUALIFIED")
    return src,stock,worker,rows,r
def zero_tests(project,zdir):
    src,stock,worker,brows,br=load_stock_gate(project)
    summaries={}
    joined=[]
    for tag in ("ZERO_CAL_14400","ZERO_CAL_2400"):
        fn,rom_h=PROFILES[tag]
        rom=take(zdir/fn,rom_h,32768)
        need(rom[0x6a00:0x799c]==stock[0x6a00:0x799c],"ZERO_CAL_BYTES_NOT_EQUAL_B25")
        out,raw,rows,end,rc,a,_=run_case(src,worker,tag,rom,rom_h)
        exact_inputs=rows["APPLIED"]==brows["APPLIED"]
        rec=emit_run_receipt(out,raw,rows,end,rc,a,{"all_actual_inputs_and_ticks_equal_stock":exact_inputs,"stock_run_id":br["run_id"]})
        if not (exact_inputs and rec["classification"]=="COMPLETE_MODEL"):
            log({"stage":tag,"result":"NOT_COMPARABLE","run_id":rec["run_id"],"terminal":end,"same_actual_inputs":exact_inputs})
            raise ValueError("ZERO_CAL_NOT_FULL_COMPARISON:"+tag)
        pairs=0; scoped=0; different=0; same_diff=0
        for b,c in zip(brows["SAMPLE"],rows["SAMPLE"],strict=True):
            x,y=sample_dict(b),sample_dict(c)
            need(x["slot"]==y["slot"],"ACTUAL_SAMPLE_SLOT_MISMATCH")
            compare=x["tick_model"]==y["tick_model"]
            xval,yval=x["W44D8_RAW16"],y["W44D8_RAW16"]
            pairs+=1;scoped+=compare;different+=(xval!=yval);same_diff+=compare and xval!=yval
            joined.append((tag,br["run_id"],rec["run_id"],x["slot"],x["tick_model"],y["tick_model"],int(compare),
                xval,yval,yval-xval,x["R8C_RAW16"],y["R8C_RAW16"]))
        x,s=sample_dict(brows["SAMPLE"][46]),sample_dict(rows["SAMPLE"][46])
        q={"candidate_run_id":rec["run_id"],"stock_run_id":br["run_id"],"candidate_rom_sha256":rom_h,
           "candidate_native_stdout_sha256":sha(raw),"candidate_isolation_sha256":rec["isolation_sha256"],
           "terminal":end,"equal_inputs_with_exact_applied_ticks":72,"sample_pairs":pairs,
           "sample_pairs_at_same_tick":scoped,"W44D8_differences_same_slot":different,"W44D8_differences_same_tick":same_diff,
           "slot46":{"same_tick":x["tick_model"]==s["tick_model"],"B25":x,"ZERO_CAL":s,
            "interpretation":"EXACT_SHARED_MODEL_TICK" if x["tick_model"]==s["tick_model"] else "SAME_SLOT_ONLY_OBSERVER_NEEDED"}}
        summaries[tag]=q
        log({"stage":tag,"result":"NATIVE_COMPLETE",**q})
    write(STAGE/"B25_ZeroCal_Passive_Slot_Pairs.csv",csvbytes(
         ("profile","stock_run_id","candidate_run_id","slot","stock_sample_tick","candidate_sample_tick","same_tick",
          "B25_W44D8_RAW16","ZERO_W44D8_RAW16","same_slot_delta_RAW16","B25_R8C_RAW16","ZERO_R8C_RAW16"),joined))
    write(STAGE/"B25_ZeroCal_Passive_Receipt.json",jsonstr(
         {"schema":"motronic405.zero_cal.passive_comparison.v1","pins":PINS,"B25":br,"comparisons":summaries,
          "status":"VIRTUAL_PASSIVE_EXACT_APPLIED_INPUTS_RAW_NOT_PHYSICAL","model_clock_hz":8_000_000,
          "scope":"No client commands, external network, K-line, physical ECU, or firmware modification"}))
def main():
    need((os.uname().sysname,os.uname().machine)==("Linux","x86_64"),"AUDITED_X86_64_PLATFORM_REQUIRED")
    p=argparse.ArgumentParser()
    p.add_argument("--workspace",type=Path,required=True)
    p.add_argument("phase",choices=("stock","zeros"))
    p.add_argument("--zero-input-dir",type=Path)
    a=p.parse_args()
    if a.phase=="stock":
        need(a.zero_input_dir is None,"STOCK_HAS_NO_CANDIDATE_INPUT")
        stock_test(a.workspace)
    else:
        need(a.zero_input_dir is not None,"EXACT_CANDIDATE_INPUT_DIRECTORY_REQUIRED")
        zero_tests(a.workspace,a.zero_input_dir)
if __name__=="__main__":
    try:main()
    except (ValueError,OSError,KeyError,zipfile.BadZipFile) as e:
        log({"result":"FAIL_CLOSED","reason":str(e)})
        raise SystemExit(1)

