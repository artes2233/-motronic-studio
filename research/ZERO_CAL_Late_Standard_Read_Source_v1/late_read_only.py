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


# Evidence-only reference for the old, narrow diagnostic operation list.
SEALED="193270934402e0fb756286337bb7351fecfbb02e49eb53b99fc5e7399933f855"
WIRE="24c5eba458e2fa57ad8b8e40ea2441f02317fa850b8349efa3628229c28dbfd4"
R3_MODEL="e207798d99fc1e13588d67573ec08ef3b211e23665013b5ba96fb96c45b8520d"
PRIOR_LATE_CONTROL={"old_stock_first_byte_tick":97561794,"old_stock_native_close_tick":104344316,
 "archive_sha256":"6686872f8097a2668e0ce95b116bad3d0fcbf301dfaa6f1561260a71e40e6b79",
 "previous_Q_exact_ROM":"74c5389e7935f46512bea34f53dc32ca894da4c8e80d0885f5e39a2420e99990",
 "scope":"Old B25 and BOOTWIN Q at a +80,000,000-tick wake shift; recovered primary operation template is sealed archived stock B25."}
SHIFT=80_000_000
FIELDS_END=("tick retired wake_count plant_count wire_count store_count queued received stops drops "
            "software_resets watchdog hsi_dropped uart_overrun uart_collision native_immutable").split()
def baselines(project):
    stock=take(project/"stock25/b25/7951.bin",PINS["stock"],32768)
    members={}
    with open_zip(take(project/"Motronic_405_Workbench_Engine_Mode_Matrix_v1.zip",PINS["workbench_matrix_zip"])) as z:
        for k in ("core58.inc","board.inc","guard_offline.py","mask.bin"):
            m=z.read("tools/r3/"+k)
            need(sha(m)==PINS[k],"DIAG_CORE_PIN:"+k)
            members[k]=m
        r3=z.read("tools/r3/stock_405_model_host.cpp")
        need(sha(r3)==R3_MODEL and z.read("tools/r3/7951.bin")==stock,"R3_SOURCE_OR_STOCK_PIN")
    with open_zip(take(project/"Motronic_405_B25_C4_Sealed_Standard_DME31_Witness_v1.zip",SEALED)) as z:
        pins=json.loads(z.read("pins/admission_manifest.json"))
        need(set(pins["allowed_rom_sha256"])=={"B25","C4"} and pins["allowed_rom_sha256"]["B25"]==PINS["stock"] and
             pins["mask_sha256"]==PINS["mask.bin"],"FIXED_PROFILE_REFERENCE_PIN")
        s=json.loads(z.read("raw/B25/result.json"))
        w=z.read("raw/B25/native_wire.csv")
        need(s["verdict"]=="PASS_FRESH_STANDARD_NAMED_VM_READS" and s["id_native"]=="5040021620" and
             len(s["named_frames"])==2 and s["native_closed_tick"]==24347708 and
             sha(w)==s["wire_sha256"]==WIRE,"NATIVE_CONTROL_WIRE_PIN")
        base=list(csv.DictReader(io.StringIO(w.decode("ascii"))))
        boot=z.read("pins/expected_fixed_boot.csv").decode("ascii").splitlines()
        plant=json.loads(z.read("pins/expected_applied_slots.json"))
    original=[tuple(int(x[k]) for k in ("model_tick","ecu_byte","client_byte_or_none","schedule_delay_ticks")) for x in base]
    need(len(original)==42 and sum(x[2]>=0 for x in original)==40,"SEALED_WIRE_ROW_COUNT")
    wire=[]
    anchors=[]
    for clk,rx,tx,d in original:
        abs_tick=0
        need(0<=rx<=255 and -1<=tx<=255,"SEALED_BYTE")
        if d>3200:
            abs_tick=clk+d+SHIFT;anchors.append(abs_tick)
        else:
            need((tx==-1 and d==0) or (tx>=0 and d==3200),"SEALED_TEMPLATE_SCHEDULE")
        wire.append((rx,tx,d if not abs_tick else 0,abs_tick))
    need(anchors==[100_000_000,102_000_000,104_000_000],"SEALED_READ_AND_CLOSE_TIME_ANCHORS")
    need(original[0][1:]==(85,-1,0) and original[1][2:]==(-1,0),"PRE_WAKE_NO_CLIENT_INPUT")
    adc={}
    wake=[]
    controls={}
    for line in boot:
        t,kind,reg,av=line.split(";")
        t,reg,av=map(int,(t,reg,av))
        if kind=="ADC": 
            need(t==0 and reg not in adc and 0<=reg<8 and 0<=av<=1023,"INITIAL_ADC")
            adc[reg]=av
        elif kind=="BUS":
            need(reg==24640 and av in (0,1),"WAKE_BUS")
            wake.append((t+SHIFT if t else 0,av))
        else:
            need(t==0 and reg==0 and kind not in controls,"BOOT_CONTROL_ONCE")
            controls[kind]=av
    need(set(adc)==set(range(8)) and len(wake)==11 and wake[0]==(0,1) and wake[1]==(80068182,0) and 
         controls=={"BOARD":32,"PHASE_STUDY_AFTER_BOOT":1},"EXACT_WAKE_AND_PHASE_FIXTURE")
    ps=[]
    for k,row in enumerate(plant):
        t=row["applied_tick"]
        prm=row["values"]
        need(row["slot"]==k and row["scheduled_model_input_tick"]==t and row["phase_input_enabled"] is True and
             row["reference_phase_clock_fixture"] is False,"STABLE_MODEL_FIXTURE")
        ps.append((t+SHIFT,row["rpm_milli"],row["crank_model_halfslot_ticks"],
                   [prm[n] for n in ("ADC0","ADC2","ADC3","ADC6","MUX0","MUX1")]))
    need([x[0] for x in ps]==[99680000,101680000],"SEMI_DYNAMIC_PLANT_ANCHORS")
    fixture={"schema":"motronic405.late_standard_read_sealed_fixture.v1","source_standard_archive_sha256":SEALED,
             "native_B25_early_wire_sha256":WIRE,"shift_model_ticks":SHIFT,"initial_adc":[adc[x] for x in range(8)],
             "wake_schedule":wake,"plant_schedule":ps,"wire_template_expected_guest_pairs_and_delays":wire,
             "permitted_jobs":["FACTORY_ID","STATUS_MOTORDREHZAHL","STATUS_MOTORTEMPERATUR","STANDARD_CLOSE"],
             "no_remote_transport":True,"deadline_ticks":108000000}
    return members,stock,r3,fixture,s,original
def gen_cpp(base,fixture):
    text=base.decode("ascii")
    prefix=text[:text.index("static void serial_record(")]
    # The existing frame decoder and crank model are reused. No stdin, scenario input or unrestricted serial helper is reused.
    need("static int decode8(" in prefix and "static ofstream wire;" in prefix,"R3_TRUSTED_FRAME_DECODER")
    prefix=prefix.replace("#include <bitset>","#include <bitset>\n#include <array>").replace("static ofstream wire;\n","")
    crank=text[text.index("struct ModelCrank {"):text.index("struct IdealRx{")]
    def literal(x): return "{"+",".join(str(n) for n in x)+"}"
    def arraycode(n,typ,seq):
        return "static constexpr array<"+typ+","+str(len(seq))+"> "+n+"={{"+",".join(seq)+"}};\n"
    pre="struct WA{u64 tick;unsigned level;};\nstruct PS{u64 tick;unsigned rpm;array<unsigned,6> raw;};\nstruct WX{int response,client;u64 delay,absolute;};\n"
    pre+=arraycode("initial_adc","unsigned",[str(n) for n in fixture["initial_adc"]])
    pre+=arraycode("wake_ledger","WA",[literal(x) for x in fixture["wake_schedule"]])
    pre+=arraycode("plant_ledger","PS",["{"+str(t)+","+str(r)+","+literal(a)+"}" for t,r,h,a in fixture["plant_schedule"]])
    pre+=arraycode("wire_ledger","WX",[literal(x) for x in fixture["wire_template_expected_guest_pairs_and_delays"]])
    tail=take(STAGE/"late_kernel_fragment.txt").decode("ascii")
    need("cin>>" not in prefix+crank+pre+tail,"NO_HOST_CLIENT_INPUT")
    return (prefix+crank+pre+tail).encode("ascii")
def diagnose_native(raw,ref,oldp,expected):
    logrows=list(csv.reader(io.StringIO(raw.decode("ascii")),strict=True))
    need(logrows and logrows[0]==["BEGIN","0","8320"] and logrows[-1][0]=="END" and len(logrows[-1])==18,"NATIVE_DIAG_BEGIN_TERMINAL_REQUIRED")
    out=defaultdict(list)
    for row in logrows[1:-1]:
        need(row and row[0] in ("SBUF_STORE","WIRE","WAKE_APPLIED","PLANT_APPLIED","VIRTUAL_RX_SCHEDULE",
              "VIRTUAL_RX_DELIVERED","VIRTUAL_RX_STOP","NATIVE_CLOSE_PC","FENCED_AT_GUEST_BYTE"),"UNSUPPORTED_NATIVE_OBSERVATION")
        out[row[0]].append(list(map(int,row[1:])))
    end=dict(zip(FIELDS_END,map(int,logrows[-1][2:]),strict=True))
    end["reason"]=logrows[-1][1]
    need(end["native_immutable"]==1 and end["wake_count"]==len(out["WAKE_APPLIED"]) and end["plant_count"]==len(out["PLANT_APPLIED"]) and
         end["wire_count"]==len(out["WIRE"]) and end["store_count"]==len(out["SBUF_STORE"]),"NATIVE_DIAG_TERMINAL_COUNTER")
    if end["reason"]!="NATIVE_CLOSED":
        return out,end,None
    need((end["queued"],end["received"],end["stops"],end["drops"],end["wire_count"],end["store_count"],
          end["wake_count"],end["plant_count"])==(40,40,40,0,42,42,11,2),"NATIVE_DIAG_FULL_COUNTS")
    need(not any(end[q] for q in ("software_resets","watchdog","hsi_dropped","uart_overrun","uart_collision")),"NATIVE_DIAG_NO_FAULT")
    need(len(out["NATIVE_CLOSE_PC"])==2 and [r[1] for r in out["NATIVE_CLOSE_PC"]]==[0x26ad,0x26b0] and
         out["NATIVE_CLOSE_PC"][-1][0]==end["tick"],"EXACT_GUEST_CLOSE_SEQUENCE")
    for i,((t,l),e) in enumerate(zip(ref["wake_schedule"],out["WAKE_APPLIED"],strict=True)):
        need(e[:2]==[i,t] and t<=e[2]<=t+512 and e[3]==l,"EXACT_WAKE_MODEL_DELIVERY")
    for i,((t,rpm,half,a),e) in enumerate(zip(ref["plant_schedule"],out["PLANT_APPLIED"],strict=True)):
        need(e==[i,t,t,rpm,half,1,0,*a],"EXACT_STABLE_PLANT_MODEL_DELIVERY")
    queued=[]
    for i,(x,s,original,v) in enumerate(zip(out["WIRE"],out["SBUF_STORE"],oldp,ref["wire_template_expected_guest_pairs_and_delays"],strict=True)):
        tx_tick=s[1]+10*s[4]
        need(s[0]==i and x[0]==i and s[3]==x[2]==original[1] and x[3]==original[2] and tx_tick<=x[1]<=tx_tick+512,
             "ACTUAL_GUEST_SBUF_AND_FIXED_WIRE_TEMPLATE")
        need(x[4]==(v[3]-x[1] if v[3] else v[2]),"EXACT_SEALED_WIRE_DELAYS")
        if x[3]>=0:queued.append([len(queued),x[1]+x[4],x[3]])
    need(out["VIRTUAL_RX_SCHEDULE"]==queued,"ACTUAL_SEALED_VIRTUAL_QUEUE")
    for v,r,s in zip(queued,out["VIRTUAL_RX_DELIVERED"],out["VIRTUAL_RX_STOP"],strict=True):
        i,t,octet=v
        need(r[0]==i and r[2:]==[octet,0] and t+3040<=r[1]<=t+3552 and s[0]==i and
              t+3360<=s[1]<=t+3872 and s[2:]==[0,1],"EXACT_BYTE_DELIVERY_AND_STOP")
    need(out["VIRTUAL_RX_STOP"][-1][1]<end["tick"],"STANDARD_CLOSE_AFTER_LAST_BYTE")
    a=bytes(w[2] for w in out["WIRE"])
    identity=expected["id_native"].encode("ascii")
    marker=bytes.fromhex("0d01f6")+identity+b"\x03"
    need(a.count(marker)==1,"FULL_ID_NATIVE_RESPONSE")
    frames={}
    for j in expected["named_frames"]:
        payload=bytes.fromhex(j["raw_frame_hex"])
        need(a.count(payload)==1,"FULL_NAMED_NATIVE_RESPONSE")
        pos=a.index(payload)
        frames[j["job"]]={"native_frame_hex":payload.hex(),"response_complete_model_tick":out["WIRE"][pos+len(payload)-1][1],
                            "raw":j["raw"],"display":j["diagnostic_display"],"display_unit":j["unit"],
                            "display_provenance":"same native raw as pinned stock DME31 display; not physical measurement"}
    result={"ID":{"ASCII":expected["id_native"],"native_frame_hex":marker.hex(),
                  "response_complete_model_tick":out["WIRE"][a.index(marker)+len(marker)-1][1]},
            "RPM":frames["STATUS_MOTORDREHZAHL"],"ECT":frames["STATUS_MOTORTEMPERATUR"]}
    return out,end,result

def build_case(m,code,fixture):
    work=STAGE/"build_case";work.mkdir(mode=0o700)
    for n in ("guard_offline.py","core58.inc","board.inc"):
        write(work/n,m[n])
    write(STAGE/"sealed_fixture.json",jsonstr(fixture));write(work/"late_standard_observer.cpp",code)
    out=STAGE/"build"
    rc=launch(work,out,["/usr/bin/g++","-std=c++17","-O2","-fwrapv","/case/late_standard_observer.cpp","-o","/out/worker"],allow_build_output=True)
    if rc!=0:
        log({"stage":"SEALED_LINUX_BUILD_NO_GUEST","exit_code":rc,"stderr_tail":take(out/"stderr.log").decode("utf-8","replace").splitlines()[-16:]})
        raise ValueError("SAME_ISOLATED_BUILD_BLOCKED")
    worker=take(out/"worker",cap=2<<20)
    details={"schema":"motronic405.isolated_late_standard_read.tools.v1","source_sha256":sha(code),"same_qualified_guard_sha256":PINS["guard_offline.py"],
             "worker_sha256":sha(worker),"fixture_sha256":sha(take(STAGE/"sealed_fixture.json")),
             "attestor_sha256":sha(take(STAGE/"attest.py")),"test_only_scope":"NO_PHYSICAL_IO_ONLY_THREE_STANDARD_READ_JOBS_AND_CLOSE"}
    write(STAGE/"build_receipt.json",jsonstr(details))
    log({"stage":"SEALED_BUILD_READY_NO_GUEST",**details})
    return worker

def live(profile,rom,m,fixture,expected,prior,worker):
    fn,rd=PROFILES[profile]
    need(len(rom)==32768 and sha(rom)==rd,"ONLY_EXACT_REQUESTED_FIRMWARE_SHA")
    checked=jsonget(STAGE/"build_receipt.json")
    ft=take(STAGE/"sealed_fixture.json",checked["fixture_sha256"])
    need(ft==jsonstr(fixture).encode("utf-8") and sha(worker)==checked["worker_sha256"],"SAME_COMPILED_FIXTURE_AND_WORKER")
    contents={"rom.bin":rom,"mask.bin":m["mask.bin"],"model_input.csv":ft,"worker":worker,
              "guard_offline.py":m["guard_offline.py"],"attest.py":take(STAGE/"attest.py",checked["attestor_sha256"])}
    case=STAGE/("files_"+profile);case.mkdir(mode=0o700)
    for k,d in contents.items():
        write(case/k,d,0o500 if k=="worker" else 0o400)
    token=uuid.uuid4().hex
    host=json.dumps({k:os.readlink("/proc/self/ns/"+k) for k in ("mnt","pid","ipc","uts")},separators=(",",":"))
    target=STAGE/profile
    ec=launch(case,target,["/usr/bin/python3","-I","-B","/case/attest.py",profile,token,rd,PINS["mask.bin"],
                           sha(ft),sha(worker),host])
    stderr=take(target/"stderr.log")
    attest=[v.split(b",",1)[1] for v in stderr.splitlines() if v.startswith(b"ISOLATION_JSON,")]
    if len(attest)!=1:
        log({"stage":"ISOLATION_NOT_ATTESTED","case":profile,"exit_code":ec,
             "stderr_tail":stderr.decode("utf-8","replace").splitlines()[-12:]})
        raise ValueError("READ_ONLY_ISOLATION_REQUIRED")
    a=json.loads(attest[0])
    need(a["schema"]=="motronic405.emulated_stock_reads_isolation.v1" and a["run_id"]==token and
         a["case"]==profile and a["rom_sha256"]==rd and a["mask_sha256"]==PINS["mask.bin"] and
         a["native_worker_sha256"]==sha(worker) and a["input_tape_sha256"]==sha(ft) and
         a["external_client_bytes"]==0 and a["exposed_device_nodes"]==[] and
         a["network_creation_blocked"]=={n:"EPERM" for n in ("AF_INET","AF_INET6","AF_UNIX","socketpair")} and
         a["native_exec"]=="same_process_already_guarded","EXACT_ISOLATION_ATTESTATION")
    for n,d in contents.items():
        need(take(case/n)==d,"UNCHANGED_CONTAINED_FILES")
    raw=take(target/"stdout.log",cap=4<<20)
    write(target/"isolation.json",jsonstr(a))
    out,end,named=diagnose_native(raw,fixture,prior,expected)
    sc={"schema":"motronic405.virtual_late_standard_read_case.v1","profile":profile,"run_id":token,
        "rom_sha256":rd,"mask_sha256":PINS["mask.bin"],"same_process_isolation_sha256":sha(take(target/"isolation.json")),
        "worker_sha256":sha(worker),"fixture_sha256":sha(ft),"native_stdout_sha256":sha(raw),"native_exit":ec,
        "terminal":end,"native_wire_steps":len(out["WIRE"]),"observed_actual_wake":out["WAKE_APPLIED"],
        "observed_actual_plant":out["PLANT_APPLIED"],"first_key_tick":out["WIRE"][0][1] if out["WIRE"] else None,
        "named_native_results":named,"classification":"NATIVE_READ_ONLY_CLOSED" if ec==0 and named else "NOT_FULL_STANDARD_SESSION",
        "scope":"Only the three fixed stock read operations and normal close in the software ECU. No external transport."}
    if out["WIRE"]:
        write(target/"virtual_wire.csv",csvbytes(("step","model_tick","native_ECU_byte","sealed_local_client_byte_or_none","delay_model_ticks"),out["WIRE"]))
    write(target/"receipt.json",jsonstr(sc))
    log({"stage":profile,**{k:sc[k] for k in ("run_id","classification","terminal","first_key_tick","native_stdout_sha256","named_native_results")}})
    return sc

def stock(project):
    m,rom,r3,fixture,expected,prior=baselines(project)
    code=gen_cpp(r3,fixture)
    worker=build_case(m,code,fixture)
    bc=live("B25",rom,m,fixture,expected,prior,worker)
    need(bc["classification"]=="NATIVE_READ_ONLY_CLOSED" and bc["first_key_tick"]==PRIOR_LATE_CONTROL["old_stock_first_byte_tick"] and
         bc["terminal"]["tick"]==PRIOR_LATE_CONTROL["old_stock_native_close_tick"],"LATE_STOCK_REFERENCE_FIRST_BYTE_OR_NATIVE_CLOSE_DIFFERS")
    gate={"qualified":True,"same_late_first_key_and_close_ticks":True,"source_reference":PRIOR_LATE_CONTROL,
          "B25_native_stdout_sha256":bc["native_stdout_sha256"],"B25_run_id":bc["run_id"],
          "B25_receipt_sha256":sha(take(STAGE/"B25"/"receipt.json")),
          "worker_sha256":bc["worker_sha256"],"fixture_sha256":bc["fixture_sha256"]}
    write(STAGE/"late_B25_gate.json",jsonstr(gate))
    log({"stage":"B25_ACCEPTED_EXACT_LATE_CONTROL",**gate})

def candidates(project,where):
    m,b25,r3,fixture,expected,prior=baselines(project)
    g=jsonget(STAGE/"late_B25_gate.json")
    ct=json.loads(take(STAGE/"B25"/"receipt.json",g["B25_receipt_sha256"]))
    native=take(STAGE/"B25"/"stdout.log",g["B25_native_stdout_sha256"])
    obs,term,c0=diagnose_native(native,fixture,prior,expected)
    need(c0 and g["qualified"] is True and ct["first_key_tick"]==PRIOR_LATE_CONTROL["old_stock_first_byte_tick"] and
         term["tick"]==PRIOR_LATE_CONTROL["old_stock_native_close_tick"] and g["B25_run_id"]==ct["run_id"],"B25_LATE_RECHECK_GATE")
    worker=take(STAGE/"build"/"worker",g["worker_sha256"],cap=2<<20)
    need(sha(take(STAGE/"sealed_fixture.json"))==g["fixture_sha256"],"LATE_FIXTURE_RECHECK")
    ret={}
    for tag in ("ZERO_CAL_14400","ZERO_CAL_2400"):
        n,h=PROFILES[tag];rom=take(where/n,h,32768)
        need(rom[0x6a00:0x799c]==b25[0x6a00:0x799c],"EXACT_B25_CALIBRATION_SECTION")
        v=live(tag,rom,m,fixture,expected,prior,worker)
        v["actually_delivered_wake_identical_to_stock"]=v["observed_actual_wake"]==ct["observed_actual_wake"]
        v["actually_applied_plant_identical_to_stock"]=v["observed_actual_plant"]==ct["observed_actual_plant"]
        v["same_raw_native_frames_as_B25"]=bool(v["named_native_results"]) and all(v["named_native_results"][n]["native_frame_hex"]==
             c0[n]["native_frame_hex"] for n in c0)
        v["adjudication"]="PASS_COMMON_TIMING_AND_NATIVE_READS" if v["classification"]=="NATIVE_READ_ONLY_CLOSED" and all(
            v[n] for n in ("actually_delivered_wake_identical_to_stock","actually_applied_plant_identical_to_stock","same_raw_native_frames_as_B25")) else "UNKNOWN_NOT_FULL_MATCHED_SESSION"
        ret[tag]=v
        log({"stage":"MATCHED_READ_ONLY_ADJUDICATION","profile":tag,"read_verdict":v["adjudication"],
             "same_wake":v["actually_delivered_wake_identical_to_stock"],"same_plant":v["actually_applied_plant_identical_to_stock"],
             "same_raw_frames":v["same_raw_native_frames_as_B25"],"native_closed_tick":v["terminal"]["tick"] if v["named_native_results"] else None})
    write(STAGE/"ZeroCal_Standard_Late_Read_Only_Proof.json",jsonstr({"schema":"motronic405.zero_cal.standard_late_read_only.v1",
       "authority":"NATIVE_SOFTWARE_EMULATOR_ONLY_NO_PHYSICAL_K_LINE", "old_late_reference":PRIOR_LATE_CONTROL,
       "B25":ct,"candidate":ret,"matrix_scope":"Only fixed late stable model, unchanged firmware, ID/RPM/ECT and close."}))
def diag_main():
    need((os.uname().sysname,os.uname().machine)==("Linux","x86_64"),"QUALIFIED_X86_64_CLOUD_ONLY")
    p=argparse.ArgumentParser();p.add_argument("--workspace",type=Path,required=True)
    p.add_argument("phase",choices=("stock","zeros"));p.add_argument("--zero-input-dir",type=Path)
    a=p.parse_args()
    if a.phase=="stock":
        need(a.zero_input_dir is None,"EXACT_STOCK_CASE_ONLY")
        stock(a.workspace)
    else:
        need(a.zero_input_dir is not None,"EXACT_ZERO_CAL_INPUT_PATH")
        candidates(a.workspace,a.zero_input_dir)

if __name__=="__main__":
    try: diag_main()
    except (OSError,ValueError,KeyError,zipfile.BadZipFile) as e:
        log({"result":"STOPPED_CLOSED","reason":str(e)})
        raise SystemExit(1)

