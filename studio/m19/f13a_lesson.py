"""One exact F13A private data-read lesson on the existing RPM A/B/A Linux host."""
from __future__ import annotations
import argparse
from dataclasses import dataclass
from datetime import datetime,timezone
import io
from pathlib import Path
import platform
import re
import secrets
import stat
import subprocess
import tempfile
import time
import types
import zipfile

import f20a_lesson as U
from f20a_lesson import need,sha,canon,parse,sealed,write,describe,limits

HERE=Path(__file__).resolve().parent
ASSETS=HERE/"f13a_material"
URI_PREFIX="/api/mvp03/f13a-lesson/"
ROUTES=("run","graph","export","release")
PROFILE="B25_7951_F0FC_F13A_CALL132_READ_VIEW_VM_ONLY"
RECIPE="F0FC_F13A_CD33_D2_97_READ_VIEW_V1"
MODE="FRESH_F13A_VM_LESSON"
OLD_MODE="ARCHIVED_F13A_QUALIFICATION_CONTROL"
BASE_REQ={"schema":"motronic405-f13a-lesson-request.v1","recipe_id":RECIPE,"profile":PROFILE,
          "map_id":"F0FC","row_index":2,"column_index":6,"expected_old_raw":129,"new_raw":130}
ID_PINS={"job_id":r"f13ajob-[0-9a-f]{32}","run_id":r"f13arun-[0-9a-f]{32}","launcher_nonce":r"[0-9a-f]{48}"}
REC_SCHEMA="motronic405-f13a-lesson-receipt.v1"
MAN_SCHEMA="motronic405-f13a-lesson-manifest.v1"
GRAPH_SCHEMA="motronic405-f13a-lesson-graph.v1"
REC_KEYS=frozenset(("schema","recipe_id","profile","mode",*ID_PINS,"request_nonce","manifest_sha256","graph_sha256","export_sha256"))
HORIZON=18470019
MAX_REQUESTS=64
FILE_CAP=2*1024*1024
ZIP_CAP=2*1024*1024
PROOF_SHA="4b8014dda96c0eb2d73d4628848545f4c275f8f8653de566dfb2132776c01501"
ORIGINAL_RECEIPT_SHA="9b4ed6ad01dc475a2352cf3d32d7d09ff26be27d5b70261aa3893a8bbf219555"
AUDITOR_SOURCE_SHA="664126bad7d4fff46e9f456db2495bca965d9e84c878f3c89ad7c1a3292c22cc"
APP_ZIP_SHA="4f220c4b0649b497b3d439e264df88e732ca1234f66cb83ecc411c43b49476f1"
APP_HOST_SHA="b7a0bb338efd38189af7077050334362c7838b33d9be6382bacdb07e56dc56c4"
ROM_SHA="57302f5be00760fae50a1a4e033a19ba7206b0709201f44d5e21f086f4536822"
MASK_SHA="5923ed1baf97bf52dcd9b01f62e9414239412af846ad310ae63c539a473e61b8"
TAPE_SHA="123026ecaaa6bff96d43cfa69b79e006817145132af8cc5e9d472e149414004d"
WORKER_SHA="5f2fdb5d9f4f88c61f2da62f46851bfeff06d6f6abcbdaa6928d81e58d75827a"
M10_SHA="8b8112d3e0be1b17ee80d57a0ddc86fc024973d3736714bf8d5efeb5fd15eb93"
ARCHIVE_LIBFILE="libfile_fde3_f-0d07adae831481919cbf082cd3ad2555_95bc02ee52f081919164aa33f980b9a6"
NAMES=frozenset(("native_access.csv","native_steps.csv","natural_calls.csv","axis_publications.csv","adc_applied.csv",
                "summary.txt","view_events.csv","view_reads.csv","next_call_access.csv","next_call_steps.csv"))
SCENARIO=canon({"schema":"motronic405-f13a-fixed-sensor-profile.v1","recipe_id":RECIPE,"profile":PROFILE,
    "sensor_tape_sha256":TAPE_SHA,"requested_model_tick":HORIZON,"input_tape_events":6014,"uart_client":False,
    "origin":"M10_UNCHANGED_DOT49_SENSOR_PREFIX",
    "adc0_raw_transitions":[{"tick":0,"raw":111},{"tick":12000000,"raw":0},{"tick":18000000,"raw":111}]})
SCENARIO_SHA=sha(SCENARIO)
SOURCE_PINS={"rom_sha256":ROM_SHA,"mask_sha256":MASK_SHA,"worker_sha256":WORKER_SHA,"input_tape_sha256":TAPE_SHA,
  "scenario_sha256":SCENARIO_SHA,"qualification_zip_sha256":PROOF_SHA,"qualification_receipt_sha256":ORIGINAL_RECEIPT_SHA,
  "qualification_verifier_sha256":AUDITOR_SOURCE_SHA,"historical_m10_source_sha256":M10_SHA,
  "historical_rpm_aba_base_zip_sha256":APP_ZIP_SHA,"historical_rpm_aba_base_host_sha256":APP_HOST_SHA}

def regex(p,x):
    return type(x) is str and re.fullmatch(p,x) is not None

def validate_request(x):
    need(type(x) is dict and set(x)==set(BASE_REQ)|{"request_nonce"} and all(
      type(x[k]) is type(v) and x[k]==v for k,v in BASE_REQ.items()),"F13A_EXACT_RECIPE_REQUIRED")
    need(regex(r"[0-9a-f]{32}",x["request_nonce"]),"F13A_BAD_REQUEST_NONCE")
    return dict(x)

def ids_from(x):
    need(type(x) is dict and set(x)==set(ID_PINS) and all(regex(p,x[k]) for k,p in ID_PINS.items()),
         "F13A_EXACT_RECIPE_IDS_REQUIRED")
    return dict(x)

def fresh_ids():
    return {"job_id":"f13ajob-"+secrets.token_hex(16),"run_id":"f13arun-"+secrets.token_hex(16),
            "launcher_nonce":secrets.token_hex(24)}

def pins():
    return {**SOURCE_PINS,"launcher_module_sha256":sha(sealed(HERE/"f13a_lesson.py",128*1024))}

def load_checker(path):
    body=sealed(path,128*1024,AUDITOR_SOURCE_SHA)
    ns=types.ModuleType("m11_f13a_pinned_native_only")
    ns.__file__=str(path)
    exec(compile(body,"m11_f13a_pinned_native_only.py","exec"),ns.__dict__)
    return ns

def native_set(files):
    need(set(files)==NAMES and sum(map(len,files.values()))<=4*1024*1024,"F13A_NATIVE_ROLE_SET_OR_LIMIT")

def control_ledger(assets):
    o=parse(sealed(assets/"qualification_receipt.json",65536,ORIGINAL_RECEIPT_SHA))
    need(o["schema"]=="motronic405-f13a-private-view-qualification-process.v1" and
         o["scope"]=="EXACT_B25_SENSOR_ONLY_PRIVATE_DATA_READ_VIEW" and o["recipe"]==RECIPE and
         o["requested_model_tick"]==HORIZON and o["input_events"]==6014 and
         o["fresh_A_gate_checked_before_B"] is True and o["physical_ecu"] is False and
         o["uart_client"] is False and o["guest_writer"] is False and o["permitted_write"] is False,
         "F13A_EXACT_QUALIFICATION_RECEIPT")
    source={"rom":ROM_SHA,"mask":MASK_SHA,"worker":WORKER_SHA,"tape":TAPE_SHA,"m10_archive":M10_SHA}
    need(all(o["original_input_pins"][k]==v for k,v in source.items()),"F13A_QUALIFICATION_MACHINE")
    a,b=o["runs"]
    need(a["case"]=="A" and b["case"]=="B" and a["mode"]=="stock" and b["mode"]=="f13a_fixed_view" and
         a["run_id"]!=b["run_id"] and a["run_id"]=="f13a-a-"+a["launcher_nonce"] and
         a["exit_code"]==b["exit_code"]==0 and set(a["members"])==set(b["members"])==NAMES,
         "F13A_ARCHIVED_CONTROL_AND_B_HASH_ROLES")
    return a,b["members"]

@dataclass
class Source:
    rom:bytes
    mask:bytes
    cfg:bytes
    tape:bytes
    archived:dict
    control_receipt:dict
    deterministic_members:dict
    checker:object
    a:dict

def snapshot(assets,rom_path,mask_path):
    assets=Path(assets)
    rb=sealed(rom_path,32768,ROM_SHA,32768);mb=sealed(mask_path,8192,MASK_SHA,8192)
    tape=sealed(assets/"input_tape.csv",98573,TAPE_SHA,98573)
    need(tape.count(b"\n")==6014,"F13A_FIXED_SENSOR_TAPE_COUNT")
    ac,benchmark=control_ledger(assets)
    checker=load_checker(assets/"qualified_native_checker.py")
    archived={n:sealed(assets/"archived_control"/n,FILE_CAP,d["sha256"],d["bytes"])
             for n,d in ac["members"].items()}
    native_set(archived)
    need(describe(archived)==ac["members"],"F13A_ARCHIVED_A_EXACT_BYTES")
    a=checker.audit_case(archived,rb,False)
    need(a["target"]["q8_8"]==32933 and a["target"]["native_9B9A_store_raw_u16"]==40549 and
         a["later_stock"]["axis_d2"]==12 and a["later_stock"]["native_9B9A_store_raw_u16"]==37867,
         "F13A_ARCHIVED_A_READ_EFFECT_AND_LATER_STORE")
    return Source(rb,mb,SCENARIO,tape,archived,ac,benchmark,checker,a)

def native_terminal(b):
    x=b["terminal"]
    return {"model_tick":int(x["terminal_tick"]),"requested_model_tick":HORIZON,
            "overshoot":int(x["terminal_tick"])-HORIZON,"instruction_steps":int(x["steps"]),
            "input_tape_events_consumed":6014,"native_csv_row_counts":{
             "native_access.csv":int(x["native_access_rows"]),"native_steps.csv":int(x["native_pc_rows"]),
             "next_call_access.csv":int(x["next_access_rows"]),"next_call_steps.csv":int(x["next_steps"]),
             "axis_publications.csv":int(x["axis_store_rows"]),"view_reads.csv":int(x["view_reads"]),
             "view_events.csv":int(x["view_events"])},
            "guest_resets":int(x["guest_resets"]),"internal_uart_bytes":int(x["internal_uart_bytes"]),
            "no_uart_client":True,"rom_bytes_unchanged":True,"mask_bytes_unchanged":True}

def live_pair(source,files):
    native_set(files)
    # B qualification files are NOT installed or loaded. Its receipt supplies only expected deterministic hashes.
    b=source.checker.audit_case(files,source.rom,True)
    a=source.a
    need((a["target"]["product_raw_u32"],b["target"]["product_raw_u32"],b["target"]["q8_8"],
          b["target"]["native_9B9A_store_raw_u16"],b["later_stock"]["before_native_9B9A_store_raw_u16"],
          b["later_stock"]["native_9B9A_store_raw_u16"])==
          (1328714818,1335371908,33098,40752,40752,37867),"F13A_EXACT_CAUSAL_PAIR")
    need(b["later_stock"]["cell_reads"]==a["later_stock"]["cell_reads"] and
         b["later_stock"]["axis_d2"]==12 and len(b["view_reads"])==2,"F13A_LATER_STOCK_NOT_A_TARGET_REREAD")
    need(describe(files)==source.deterministic_members,"F13A_FRESH_CAPTURE_DETERMINISM")
    return b,native_terminal(b)

def point(d,path,source_role,role,member,line,row,raw,call,axis):
    return {"cycle":int(row["tick"]),"pc":row["pc"].upper(),"raw":raw,"role":role,"call_id":call,"axis_d2":axis,
            "source_member":path+member,"source_line":line,"source_sha256":sha(d[member]),
            "native_row":row,"source_role":source_role,"units":"RAW"}

def byte_source(d,path,member,row,line=None):
    if line is None:line=1+int(row["seq"])
    return {"source_member":path+member,"source_line":line,"source_sha256":sha(d[member]),"native_row":row}

def graph_lane(source,d,b,kind,lane_id):
    old=kind==OLD_MODE
    path="capture/A/" if old else "observed/"
    view=b["view_reads"]
    target=[x for x in b["target"]["cell_reads"] if x["cpu_addr"]=="f13a"]
    need(len(target)==2 and [x["pc"] for x in target]==["3703","3710"],"F13A_GRAPH_EXACT_BOTH_CELL_READS")
    series={k:[] for k in ("cell","q8","product","published44d4")}
    for i,a in enumerate(target):
        u=point(d,path,kind,"NATIVE_F13A_READ","native_access.csv",int(a["seq"])+1,a,int(a["value_raw"]),132,97)
        if not old:
            w=view[i]
            need(int(w["source_access_seq"])==int(a["seq"]) and (w["stock_raw"],w["effective_raw"])==("129","130"),
                 "F13A_GRAPH_VIEW_SEPARATE_BYTE_PROVENANCE")
            view_src=byte_source(d,path,"view_reads.csv",w,i+2)
        else:view_src=None
        u.update(stock_raw=129,effective_raw=int(a["value_raw"]),view_read_source=view_src)
        series["cell"].append(u)
    for i,t in enumerate((b["target"],b["later_stock"])):
        call=t["call_id"];axis=t["axis_d2"];member="native_access.csv" if i==0 else "next_call_access.csv"
        for name,role,number,src in (
          ("q8","NATIVE_9A55_R48_Q8_8",t["q8_8"],t["r48_operand_reads"]),
          ("product","NATIVE_9A55_PRODUCT_PAIR",t["product_raw_u32"],t["product_write_rows"]),
          ("published44d4","NATIVE_9B9A_STORE_44D4",t["native_9B9A_store_raw_u16"],t["native_9B9A_rows"][-2:])):
            r=src[0]
            p=point(d,path,kind,role,member,int(r["seq"])+1,r,number,call,axis)
            p.update(native_byte_sources=[byte_source(d,path,member,e) for e in src],
                     multi_byte_atomicity="NOT_CLAIMED")
            if name=="published44d4":p["previous_raw"]=t["before_native_9B9A_store_raw_u16"]
            series[name].append(p)
    markers=[]
    for i,r in enumerate(b["view_events"],2):
        p=point(d,path,kind,r["event"],"view_events.csv",i,r,int(r["after_effective"]),132,97)
        p.update(before_raw=int(r["before_effective"]),after_raw=int(r["after_effective"]),
                 effective_view_differences=int(r["effective_view_cells"]),guest_rom_differences=0,guest_mask_differences=0)
        markers.append(p)
    need(len(markers)==(0 if old else 2),"F13A_GRAPH_MARKER_LANE")
    return {"role":kind,"lane_id":lane_id,"series":series,"markers":markers,"fresh_run":not old,
            "record_count":1562,"next_record_count":923,"terminal_tick":18470020}

def graph(source,files,b,ids):
    a=graph_lane(source,source.archived,source.a,OLD_MODE,source.control_receipt["run_id"])
    a.update(qualification_library_id=ARCHIVE_LIBFILE,qualification_zip_sha256=PROOF_SHA,
             qualification_receipt_sha256=ORIGINAL_RECEIPT_SHA)
    r=graph_lane(source,files,b,MODE,ids["run_id"])
    return {"schema":GRAPH_SCHEMA,"profile":PROFILE,"recipe_id":RECIPE,**ids,
       "time_basis":"MODEL_CYCLES","plot_policy":"SEPARATE_RUN_LANES_NO_CROSS_JOIN",
       "physical_measurement":False,"whole_state_rollback":False,"guest_rom_changed":False,
       "series_keys":["cell","q8","product","published44d4"],"lanes":[a,r]}

def receipt(ids,req,mb,gb,zb):
    return {"schema":REC_SCHEMA,"mode":MODE,"profile":PROFILE,"recipe_id":RECIPE,**ids,
            "request_nonce":req["request_nonce"],"manifest_sha256":sha(mb),"graph_sha256":sha(gb),"export_sha256":sha(zb)}

def evidence_summary(source,b):
    a=source.a
    def small(t):
        return {k:t[k] for k in ("call_id","axis_cd","axis_d2","decoy_d3","q8_8","product_raw_u32",
              "normalized_raw_u32","normalization_shift","before_native_9B9A_store_raw_u16",
              "native_9B9A_store_raw_u16","native_9B9A_tick","native_9B9F_raw")}
    return {"map_id":"F0FC","row_index":2,"column_index":6,"cpu_addr_hex":"F13A","target_call_id":132,
            "old_new_restored_effective_raw":[129,130,129],"required_effective_reads":2,
            "archived_A_target":small(a["target"]),"fresh_B_target":small(b["target"]),
            "q8_delta":165,"product_delta":6657090,"published_44d4_delta":203,
            "later_stock_call_id":133,"later_same_cell_reread_observed":False,
            "archived_A_later_stock":small(a["later_stock"]),"fresh_B_later_stock":small(b["later_stock"]),
            "prior_44d4_history_delta":203,"later_stock_common_44d4_raw":37867}

def manifest(ids,req,process,payload,source,b,terminal):
    need(type(process) is dict and set(process)=={"pid","start_utc","end_utc","elapsed_monotonic_ns","exit","stdout_sha256"},
         "F13A_PROCESS_FIELDS")
    need(type(process["pid"]) is int and process["pid"]>0 and type(process["exit"]) is int and process["exit"]==0 and
         type(process["elapsed_monotonic_ns"]) is int and 0<process["elapsed_monotonic_ns"]<=17_000_000_000 and
         process["stdout_sha256"]==sha(payload["observed/summary.txt"]) and
         all(type(process[k]) is str and len(process[k])<=40 for k in ("start_utc","end_utc")),
         "F13A_PROCESS_RECEIPT")
    start,end=(datetime.fromisoformat(process[k]) for k in ("start_utc","end_utc"))
    need(start.utcoffset() is not None and end.utcoffset() is not None and end>=start,"F13A_PROCESS_TIME")
    return {"schema":MAN_SCHEMA,"mode":MODE,"profile":PROFILE,"recipe_id":RECIPE,**ids,"request":req,
        "request_sha256":sha(canon(req)),"pins":pins(),"fresh_run":True,"worker_executions":1,
        "control_origin":OLD_MODE,"physical_measurement":False,"physical_units":"UNKNOWN","transport":"NONE",
        "guest_rom_changed":False,"guest_mask_changed":False,"export_contains_rom":False,"whole_state_rollback":False,
        "allowed_device_write":False,"catalog_editable":False,"original_files_verified_unchanged_after":True,
        "treatment_kind":"ONE_FIXED_PRIVATE_DATA_READ_VIEW","source_qualification_matched_by_hash_only":True,
        "evidence":evidence_summary(source,b),"terminal":terminal,"process":process,
        "file_roles":{"archived_control_exported":False,"fresh_native_prefix":"observed/"},
        "files":describe(payload)}

@dataclass
class Active:
    temp:object
    ids:dict
    receipt:dict
    graph_bytes:bytes
    export_bytes:bytes

class Lesson:
    def __init__(self,root,rom,mask,assets=ASSETS):
        need(platform.system()=="Linux" and platform.machine()=="x86_64","F13A_LINUX_X86_64_REQUIRED")
        self.root=Path(root)
        self.rom_path,self.mask_path=Path(rom),Path(mask)
        self.assets=Path(assets)
        self.source=snapshot(self.assets,self.rom_path,self.mask_path)
        self.worker=sealed(self.assets/"f13a_observer",FILE_CAP,WORKER_SHA)
        self.module_sha=pins()["launcher_module_sha256"]
        self.used=set()
        self.current=None

    def close(self):
        active=self.current
        self.current=None
        if active:active.temp.cleanup()

    def ensure_inputs(self):
        p=self.assets
        need(sealed(self.rom_path,32768,ROM_SHA,32768)==self.source.rom and
             sealed(self.mask_path,8192,MASK_SHA,8192)==self.source.mask and
             sealed(p/"f13a_observer",FILE_CAP,WORKER_SHA)==self.worker and
             SCENARIO==self.source.cfg and
             sealed(p/"input_tape.csv",98573,TAPE_SHA,98573)==self.source.tape and
             pins()["launcher_module_sha256"]==self.module_sha,"F13A_RUNTIME_SOURCE_CHANGED")
        sealed(p/"qualification_receipt.json",65536,ORIGINAL_RECEIPT_SHA)
        sealed(p/"qualified_native_checker.py",128*1024,AUDITOR_SOURCE_SHA)
        for n,info in self.source.control_receipt["members"].items():
            sealed(p/"archived_control"/n,FILE_CAP,info["sha256"],info["bytes"])

    def request(self,end,body,retire_other=None):
        if end=="run":return self.run(body,retire_other)
        ids=ids_from(body)
        x=self.current
        need(x is not None and x.ids==ids,"F13A_STALE_OR_FOREIGN_RUN")
        if end=="graph":return {**x.receipt,"graph_canonical":x.graph_bytes.decode("ascii")}
        if end=="export":return x.export_bytes
        if end=="release":
            self.close()
            return {"status":"released","mode":MODE,**ids}
        raise ValueError("F13A_UNKNOWN_ROUTE")

    def run(self,body,retire_other=None):
        req=validate_request(body)
        nonce=req["request_nonce"]
        need(nonce not in self.used,"F13A_REQUEST_REPLAY")
        need(len(self.used)<MAX_REQUESTS,"F13A_REQUEST_SESSION_LIMIT")
        self.ensure_inputs()  # no roster switch or VM process for bad recipe, nonce or pin
        self.used.add(nonce)
        self.close()
        if retire_other:retire_other()
        q=self.source
        ids=fresh_ids()
        job=tempfile.TemporaryDirectory(dir=self.root,prefix="m405-f13a-lesson-")
        try:
            root=Path(job.name)
            stage=root/"private";stage.mkdir(mode=0o700)
            native=root/"observed"  # native worker requires an absent directory
            for k,blob,mode in (("worker",self.worker,0o500),("rom",q.rom,0o400),
                                ("mask",q.mask,0o400),("tape",q.tape,0o400)):
                path=stage/k;write(path,blob);path.chmod(mode)
            argv=[str((stage/k).resolve()) for k in ("worker","rom","mask","tape")]
            argv.extend((str(native.resolve()),"f13a_fixed_view"))
            outpath=root/"worker.stdout"
            start=datetime.now(timezone.utc).isoformat();t0=time.monotonic_ns()
            with outpath.open("xb") as out:
                with subprocess.Popen(argv,cwd=stage,stdin=subprocess.DEVNULL,stdout=out,stderr=subprocess.STDOUT,
                     close_fds=True,start_new_session=True,preexec_fn=limits,env={"LANG":"C","LC_ALL":"C"}) as p:
                    pid=p.pid
                    try:code=p.wait(timeout=16)
                    except subprocess.TimeoutExpired:
                        p.kill();p.wait();raise
            elapsed=time.monotonic_ns()-t0;finish=datetime.now(timezone.utc).isoformat()
            need(code==0,"F13A_NATIVE_EXIT_NONZERO")
            for k,n,h,e in (("worker",FILE_CAP,WORKER_SHA,None),("rom",32768,ROM_SHA,32768),
                            ("mask",8192,MASK_SHA,8192),("tape",98573,TAPE_SHA,98573)):
                sealed(stage/k,n,h,e)
            self.ensure_inputs()
            children=tuple(native.iterdir())
            need({f.name for f in children}==NAMES and all(stat.S_ISREG(f.lstat().st_mode) for f in children),
                "F13A_NATIVE_FILE_TYPES_OR_ROLES")
            files={n:sealed(native/n,FILE_CAP) for n in NAMES}
            std=sealed(outpath,8192)
            need(std==files["summary.txt"],"F13A_STDOUT_NOT_NATIVE_SUMMARY")
            calls,terminal=live_pair(q,files)
            gb=canon(graph(q,files,calls,ids))
            content={**{"observed/"+n:b for n,b in files.items()},"scenario.json":q.cfg,"input_tape.csv":q.tape,
                     "request.json":canon(req),"graph.json":gb,"worker.stdout":std}
            process={"pid":pid,"start_utc":start,"end_utc":finish,"elapsed_monotonic_ns":elapsed,"exit":code,
                     "stdout_sha256":sha(std)}
            m=manifest(ids,req,process,content,q,calls,terminal);mb=canon(m)
            zpath=root/"capture.zip";U.pack(zpath,content,mb)
            data=sealed(zpath,ZIP_CAP)
            rec=receipt(ids,req,mb,gb,data)
            self.current=Active(job,ids,rec,gb,data)
            return {**rec,"manifest":m,"manifest_canonical":mb.decode("ascii"),
                    "scope":"ONE_FIXED_PRIVATE_DATA_READ_VIEW; NO_ECU; NEVER_EXPORT_ROM"}
        except BaseException:
            job.cleanup()
            raise

def verify_bundle(zpath,external,rom_path,mask_path,assets=ASSETS):
    need(type(external) is dict and set(external)==REC_KEYS and tuple(external[k] for k in
        ("schema","mode","profile","recipe_id"))==(REC_SCHEMA,MODE,PROFILE,RECIPE) and
        regex("[0-9a-f]{32}",external["request_nonce"]) and
        all(regex("[0-9a-f]{64}",external[k]) for k in ("manifest_sha256","graph_sha256","export_sha256")),
        "F13A_DETACHED_RECIPE_RECEIPT_REQUIRED")
    ids=ids_from({k:external[k] for k in ID_PINS})
    data=sealed(zpath,ZIP_CAP)
    need(sha(data)==external["export_sha256"],"F13A_EXTERNAL_EXPORT_SHA_MISMATCH")
    roles={"manifest.json","scenario.json","input_tape.csv","request.json","graph.json","worker.stdout",
           *("observed/"+n for n in NAMES)}
    with zipfile.ZipFile(io.BytesIO(data)) as z:
        info=z.infolist()
        need(len(info)==len(roles) and {i.filename for i in info}==roles,"F13A_EXACT_EXPORT_ROLES")
        payload={}
        estimated=0
        for i in info:
            cap=FILE_CAP if i.filename.startswith("observed/") else 128*1024
            estimated+=i.file_size
            need(i.file_size<=cap and estimated<=33*1024*1024 and not stat.S_ISLNK(i.external_attr>>16)
                and not i.flag_bits&1 and i.compress_type in (zipfile.ZIP_DEFLATED,zipfile.ZIP_STORED),
                 "F13A_BAD_EXPORT_FORMAT")
            with z.open(i) as f:p=f.read(cap+1)
            need(len(p)==i.file_size,"F13A_EXPORT_MEMBER_LENGTH")
            payload[i.filename]=p
    mb=payload.pop("manifest.json")
    gb=payload["graph.json"]
    need(sha(mb)==external["manifest_sha256"] and sha(gb)==external["graph_sha256"],
        "F13A_EXTERNAL_MANIFEST_OR_GRAPH_SHA_MISMATCH")
    m=parse(mb)
    need(type(m) is dict and m.get("files")==describe(payload),"F13A_EXPORT_MEMBER_HASH_MISMATCH")
    req=validate_request(parse(payload["request.json"]))
    need(canon(req)==payload["request.json"] and req["request_nonce"]==external["request_nonce"],"F13A_REQUEST_BINDING")
    q=snapshot(Path(assets),rom_path,mask_path)
    need(payload["scenario.json"]==q.cfg and payload["input_tape.csv"]==q.tape and
         payload["worker.stdout"]==payload["observed/summary.txt"],"F13A_EXACT_SCENARIO_TAPE_STDOUT")
    files={n:payload["observed/"+n] for n in NAMES}
    calls,term=live_pair(q,files)
    need(gb==canon(graph(q,files,calls,ids)),"F13A_NATIVE_GRAPH_RECONSTRUCTION")
    need(mb==canon(manifest(ids,req,m["process"],payload,q,calls,term)),"F13A_NATIVE_MANIFEST_RECONSTRUCTION")
    need(external==receipt(ids,req,mb,gb,data),"F13A_DETACHED_IDENTITIES")
    return {"status":"VERIFIED_HOST_F13A_LESSON_ARCHIVE_REOPENED","new_run":False,"fresh_run":False,
        "physical_measurement":False,"recipe_id":RECIPE,"whole_state_rollback":False,"receipt":external,
        "evidence":evidence_summary(q,calls),"terminal":term}

def cli():
    p=argparse.ArgumentParser(description=__doc__)
    for opts in ("verify","trusted-receipt","rom","mask"):
        p.add_argument("--"+opts,type=Path,required=True)
    a=p.parse_args()
    print(canon(verify_bundle(a.verify,parse(sealed(a.trusted_receipt,16384)),a.rom,a.mask)).decode("ascii"),end="")
if __name__=="__main__":cli()
