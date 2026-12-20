"""One fixed F8CA stock-VM data-read view, never a device or guest writer."""
from __future__ import annotations
import argparse
import ast
from collections import Counter,defaultdict
import csv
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

# Unchanged RPM host already uses these generic local file/JSON/limit helpers.
import f20a_lesson as U
from f20a_lesson import need,sha,canon,parse,sealed,write,describe,limits

HERE=Path(__file__).resolve().parent
ASSETS=HERE/"f8ca_material"
URI_PREFIX="/api/mvp03/f8ca-lesson/"
ROUTES=("run","graph","export","release")
PROFILE="B25_7951_F8CA_CALL3_READ_VIEW_VM_ONLY"
RECIPE="F8CA_C9_3_READ_VIEW_V1"
MODE="FRESH_F8CA_VM_LESSON"
OLD_MODE="ARCHIVED_F8CA_QUALIFICATION_CONTROL"
BASE_REQ={"schema":"motronic405-f8ca-lesson-request.v1","recipe_id":RECIPE,"profile":PROFILE,
          "map_id":"F8C4","cell_index":0,"expected_old_raw":37,"new_raw":38}
ID_PINS={"job_id":r"f8cajob-[0-9a-f]{32}","run_id":r"f8carun-[0-9a-f]{32}","launcher_nonce":r"[0-9a-f]{48}"}
REC_SCHEMA="motronic405-f8ca-lesson-receipt.v1"
MAN_SCHEMA="motronic405-f8ca-lesson-manifest.v1"
GRAPH_SCHEMA="motronic405-f8ca-lesson-graph.v1"
REC_KEYS=frozenset(("schema","recipe_id","profile","mode",*ID_PINS,"request_nonce","manifest_sha256","graph_sha256","export_sha256"))
HORIZON=2_654_321
MAX_REQUESTS=64
FILE_CAP=4*1024*1024
ZIP_CAP=2*1024*1024
PROOF_SHA="b28849479a23b99c734a998658d496b5fc37af6df525e3b8584b7e1df58dbab8"
ORIGINAL_RECEIPT_SHA="671fb3a28b8c78cf5481bab0d455a28e900835eceedb3f5445a81ac2b614d29d"
AUDITOR_SOURCE_SHA="e6b46aca9e64bf241e54018bf3caf2a9269472b95660dee6c8c55c8e9d2ebeff"
APP_ZIP_SHA="d342571d2b480f7450bc9c865f422ceeb7bb6d0a893c2d380bcb55008bc58f12"
APP_HOST_SHA="6b436f93ce68b79b78626a3e0cddc89c4ee0f38851597a75668dfa13ea2a90be"
ROM_SHA="57302f5be00760fae50a1a4e033a19ba7206b0709201f44d5e21f086f4536822"
MASK_SHA="5923ed1baf97bf52dcd9b01f62e9414239412af846ad310ae63c539a473e61b8"
SCENARIO_SHA="813a9ee06c980d51a2dd8e4d65b61332a67bd8c52c25639a1ae78b5d04b03040"
TAPE_SHA="8c68b6caeb9afcd67b4daacebca1e3602f65203ad78bbd6a3f867be791ee2098"
WORKER_SHA="d1e086eacdf974ee1c032e0d2908d95d8449b1e926119367073a33959c93486a"
ARCHIVE_LIBFILE="libfile_fde3_f-a7424c2c46f08191828de2903eda0bb3_95bc02ee52f081919164aa33f980b9a6"
NAMES=frozenset(("adc_conversions.csv","adc_lifecycle.csv","adc_ram_access.csv","adc_result_reads.csv",
                "bus_outputs.csv","diagnostics.csv","engine_status.csv","exchange.csv","maps.csv","speed.csv","summary.txt",
                "trace.csv","f8c4_access.csv","f8c4_phases.csv","f8c4_view.csv"))
SOURCE_PINS={
    "rom_sha256":ROM_SHA,"mask_sha256":MASK_SHA,"worker_sha256":WORKER_SHA,"scenario_sha256":SCENARIO_SHA,
    "input_tape_sha256":TAPE_SHA,"qualification_zip_sha256":PROOF_SHA,"qualification_receipt_sha256":ORIGINAL_RECEIPT_SHA,
    "qualification_verifier_sha256":AUDITOR_SOURCE_SHA,"historical_rpm_base_zip_sha256":APP_ZIP_SHA,
    "historical_rpm_base_host_sha256":APP_HOST_SHA,
}

def regex(p,x):
    return type(x) is str and re.fullmatch(p,x) is not None

def validate_request(x):
    need(type(x) is dict and set(x)==set(BASE_REQ)|{"request_nonce"} and all(
         type(x[k]) is type(v) and x[k]==v for k,v in BASE_REQ.items()),"F8CA_EXACT_RECIPE_REQUIRED")
    need(regex(r"[0-9a-f]{32}",x["request_nonce"]),"F8CA_BAD_REQUEST_NONCE")
    return dict(x)

def ids_from(x):
    need(type(x) is dict and set(x)==set(ID_PINS) and all(regex(p,x[k]) for k,p in ID_PINS.items()),
         "F8CA_EXACT_RECIPE_IDS_REQUIRED")
    return dict(x)

def fresh_ids():
    return {"job_id":"f8cajob-"+secrets.token_hex(16),"run_id":"f8carun-"+secrets.token_hex(16),
            "launcher_nonce":secrets.token_hex(24)}

def rows(data):
    r=csv.DictReader(io.StringIO(data.decode("ascii")),delimiter=";")
    need(r.fieldnames and len(r.fieldnames)==len(set(r.fieldnames)),"F8CA_BAD_CSV_HEADER")
    out=list(r)
    need(all(None not in x and None not in x.values() for x in out),"F8CA_BAD_CSV_ROW")
    return out

def pins():
    return {**SOURCE_PINS,"launcher_module_sha256":sha(sealed(HERE/"f8ca_lesson.py",128*1024))}

def load_qualified_checker(source):
    """Reuse named pure functions from the pinned M8 verifier, never its launcher."""
    src=sealed(source,128*1024,AUDITOR_SOURCE_SHA)
    tree=ast.parse(src,filename="m8_pinned_archive_verifier.py")
    fun={"hexpart","exact_images","dec","int16","f8q","projected","read_run","reconstruct","terminal"}
    constants={"CELL","NEIGH","OFF","CALL","START","USE","RESTORE","PHASES"}
    defs=[];seen=set()
    for n in tree.body:
        if isinstance(n,ast.FunctionDef) and n.name in fun:
            defs.append(n);seen.add(n.name)
        if isinstance(n,ast.Assign) and len(n.targets)==1:
            t=n.targets[0]
            targets=t.elts if isinstance(t,ast.Tuple) else (t,)
            ns={u.id for u in targets if isinstance(u,ast.Name)}
            if ns and ns.issubset(constants):
                ast.literal_eval(n.value)   # no top-level effect outside pure literal definitions
                defs.append(n);seen.update(ns)
    need(seen==fun|constants,"F8CA_QUALIFICATION_VERIFIER_INTERFACE")
    env={"PINS":{"rom":ROM_SHA,"mask":MASK_SHA},"STOP":HORIZON,"expect":need,"sha":sha,"rows":rows,
         "defaultdict":defaultdict,"Counter":Counter}
    ns=types.ModuleType("m8_pinned_archive_verifier_subset")
    ns.__dict__.update(env)
    exec(compile(ast.Module(body=defs,type_ignores=[]),"m8_pinned_archive_verifier.py","exec"),ns.__dict__)
    return ns

def native_set(files):
    need(set(files)==NAMES and sum(map(len,files.values()))<=32*1024*1024,"F8CA_NATIVE_ROLE_SET_OR_LIMIT")

def inventory_from_receipt(assets):
    old=sealed(assets/"qualification_receipt.json",65536,ORIGINAL_RECEIPT_SHA)
    o=parse(old)
    need(o["schema"]=="motronic405-f8ca-process-evidence.v1" and o["scope"]=="private-linux-vm-not-hardware"
         and o["requested_model_tick"]==HORIZON and o["input_tape_events"]==1346 and
         o["original_files_rehashed_after_all"] is True and o["transport"] is False,
         "F8CA_QUALIFICATION_RECEIPT_SCOPE")
    subset={"rom":ROM_SHA,"mask":MASK_SHA,"tape":TAPE_SHA,"scenario":SCENARIO_SHA,"worker":WORKER_SHA}
    need(all(o["inputs_sha256"][k]==v for k,v in subset.items()),"F8CA_QUALIFICATION_SOURCE_ID")
    cur={r["case"]:r for r in o["runs"]}
    need(list(cur)==["PassiveReference","A","B","Restock","B_repeat"],"F8CA_KNOWN_QUALIFICATION_CASES")
    for lab,mode in (("A","stock"),("Restock","stock"),("B","fixed_view"),("B_repeat","fixed_view")):
        r=cur[lab]
        need(r["mode"]==mode and r["exit"]==0 and r["worker_sha256"]==WORKER_SHA and
             r["physical"] is False and set(r["members"])==NAMES,"F8CA_ARCHIVE_MEMBER_ROLES")
    need(cur["A"]["members"]==cur["Restock"]["members"] and cur["B"]["members"]==cur["B_repeat"]["members"],
         "F8CA_PREVIOUS_QUALIFICATION_REPEAT")
    return cur["A"],cur["B"]["members"]

@dataclass
class Source:
    rom:bytes
    mask:bytes
    cfg:bytes
    tape:bytes
    archived:dict
    control_receipt:dict
    deterministic_treatment_members:dict
    checker:object
    control_calls:dict

def snapshot(assets,rom_path,mask_path):
    assets=Path(assets)
    rb=sealed(rom_path,32768,ROM_SHA,32768);mb=sealed(mask_path,8192,MASK_SHA,8192)
    cfg=sealed(assets/"scenario.json",8192,SCENARIO_SHA)
    tape=sealed(assets/"input_tape.csv",65536,TAPE_SHA)
    need(tape.count(b"\n")==1346 and parse(cfg)["duration_model_cycles"]==HORIZON,"F8CA_TAPE_OR_HORIZON")
    check=load_qualified_checker(assets/"verify_m8_exact.py")
    check.exact_images(rb,mb)
    ac,benchmark=inventory_from_receipt(assets)
    archived={}
    for n,d in ac["members"].items():
        archived[n]=sealed(assets/"archived_control"/n,FILE_CAP,d["sha256"],d["bytes"])
    native_set(archived)
    need(describe(archived)==ac["members"],"F8CA_ARCHIVED_CONTROL_NOT_EXACT")
    check.terminal(archived)
    calls=check.reconstruct(*check.read_run(archived),rb,False)
    need((calls[3]["q8_8"],calls[3]["filter_out_raw_u32"],calls[4]["q8_8"],calls[4]["filter_out_raw_u32"])==
         (9472,6257908,9472,10395112),"F8CA_ARCHIVED_EXPECTED_EFFECT")
    return Source(rb,mb,cfg,tape,archived,ac,benchmark,check,calls)

def live_pair(source,files):
    native_set(files)
    # Archived B supplies only trusted determinism hashes. It cannot supply new bytes.
    term=source.checker.terminal(files)
    calls=source.checker.reconstruct(*source.checker.read_run(files),source.rom,True)
    a,b=source.control_calls,calls
    before=[r for r in rows(source.archived["f8c4_access.csv"]) if int(r["cycle"])<571280]
    now=[r for r in rows(files["f8c4_access.csv"]) if int(r["cycle"])<571280]
    need(len(now)==91 and now==before and a[1]==b[1] and a[2]==b[2] and b[4]["read_rows"]==a[4]["read_rows"],
         "F8CA_PRE_APPLY_OR_RESTORE_WITNESS")
    need(all(e[3]["axis_c9_raw"]==e[4]["axis_c9_raw"]==3 for e in (a,b))
         and b[3]["filter_in_raw_u32"]==a[3]["filter_in_raw_u32"]==4178842 and
        (b[3]["q8_8"],b[3]["filter_out_raw_u32"],b[4]["q8_8"],b[4]["filter_out_raw_u32"])==
        (9728,6313716,9472,10450702),"F8CA_EXPECTED_LOCAL_CAUSAL_WITNESS")
    need(describe(files)==source.deterministic_treatment_members,"F8CA_NATIVE_CAPTURE_DETERMINISM")
    return calls,term

def graph_point(member,d,path,value,label,role,line,row,native=None):
    point={"cycle":int(row["tick_before"] if "tick_before" in row else row["cycle"]),
           "pc":row["pc"].upper(),"raw":value,"role":label,"call_id":int(row["call_id"]),
           "source_member":path+member,"source_line":line,"source_sha256":sha(d[member]),
           "source_role":role,"native_row":row,"units":"RAW"}
    if native:
        wanted=rows(d["f8c4_access.csv"])
        point["native_byte_sources"]=[{"source_member":path+"f8c4_access.csv",
                                        "source_sha256":sha(d["f8c4_access.csv"]),
                                        "source_line":1+int(r["seq"]),"native_row":r} for r in native]
        need(all(wanted[int(r["seq"])-1]==r for r in native),"F8CA_GRAPH_NATIVE_SOURCE")
        point["multi_byte_atomicity"]="NOT_CLAIMED"
    return point

def graph_lane(files,calls,kind,lane_id):
    path="capture/A/" if kind==OLD_MODE else "observed/"
    raw=rows(files["f8c4_access.csv"])
    phase={(r["call_id"],r["phase"]):(i,r) for i,r in enumerate(rows(files["f8c4_phases.csv"]),2)}
    series={k:[] for k in ("cell","q8","filter_input","filter_out")}
    for j in (3,4):
        c=calls[j];body=c["read_rows"]
        need(len(body)==1 and body[0]["cpu_addr"]=="f8ca","F8CA_GRAPH_EXACT_SELECTED_CELL")
        a=body[0];source_line=int(a["seq"])+1
        series["cell"].append(graph_point("f8c4_access.csv",files,path,int(a["effective_raw"]),
                      "NATIVE_CELL_F8CA",kind,source_line,a))
        for name,stage,value,select in (
            ("q8","PUBLISH_R54","q8_8",lambda r:r["kind"]=="W" and r["pc"]=="935e" and r["cpu_addr"] in ("54","55")),
            ("filter_input","FILTER_CALL","filter_in_raw_u32",lambda r:r["kind"]=="R" and r["pc"] in ("9361","9366")
                 and r["cpu_addr"] in ("4526","4527","4528","4529")),
            ("filter_out","PUBLISH_FILTER_HIGH","filter_out_raw_u32",lambda r:r["kind"]=="W" and r["pc"] in ("9378","937d")
                 and r["cpu_addr"] in ("4526","4527","4528","4529")),
        ):
            n,r=phase[(str(j),stage)]
            e=[x for x in raw if x["call_id"]==str(j) and select(x)]
            need(len(e)==(2 if name=="q8" else 4),"F8CA_GRAPH_NATIVE_BYTES")
            series[name].append(graph_point("f8c4_phases.csv",files,path,c[value],stage,kind,n,r,e))
    markers=[]
    for i,r in enumerate(rows(files["f8c4_view.csv"]),2):
        x=graph_point("f8c4_view.csv",files,path,int(r["new_effective"]),r["event"],kind,i,r)
        x.update(before_raw=int(r["old_effective"]),after_raw=int(r["new_effective"]),
                 effective_view_differences=int(r["effective_view_differences"]),guest_rom_differences=0)
        markers.append(x)
    need(len(markers)==(0 if kind==OLD_MODE else 2),"F8CA_GRAPH_SEPARATE_VIEW_MARKERS")
    return {"role":kind,"lane_id":lane_id,"series":series,"markers":markers,
            "fresh_run":kind==MODE,"record_count":len(raw),"terminal_tick":2654328}

def graph(source,files,calls,ids):
    a=graph_lane(source.archived,source.control_calls,OLD_MODE,source.control_receipt["run_id"])
    a.update(qualification_library_id=ARCHIVE_LIBFILE,qualification_zip_sha256=PROOF_SHA,
             qualification_receipt_sha256=ORIGINAL_RECEIPT_SHA)
    b=graph_lane(files,calls,MODE,ids["run_id"])
    return {"schema":GRAPH_SCHEMA,"profile":PROFILE,"recipe_id":RECIPE,**ids,
       "time_basis":"MODEL_CYCLES","plot_policy":"SEPARATE_RUN_LANES_NO_CROSS_JOIN",
       "physical_measurement":False,"whole_state_rollback":False,"guest_rom_changed":False,
       "series_keys":["cell","q8","filter_input","filter_out"],"lanes":[a,b]}

def receipt(ids,req,mb,gb,zb):
    return {"schema":REC_SCHEMA,"mode":MODE,"profile":PROFILE,"recipe_id":RECIPE,**ids,
            "request_nonce":req["request_nonce"],"manifest_sha256":sha(mb),"graph_sha256":sha(gb),"export_sha256":sha(zb)}

def observed_summaries(source,calls):
    a,b=source.control_calls,calls
    def small(r):
        return {k:r[k] for k in ("axis_c9_raw","q8_8","filter_normalized_q8","filter_in_raw_u32","filter_out_raw_u32")}
    return {"map_id":"F8C4","cell_index":0,"cpu_addr_hex":"F8CA","axis_c9_raw":3,"target_call_id":3,
            "old_new_restored_effective_raw":[37,38,37],"archived_A_target":small(a[3]),
            "fresh_B_target":small(b[3]),"q8_delta":256,"filter_out_delta":55808,
            "after_restore_call_id":4,"archived_A_after_restore_reference":small(a[4]),
            "fresh_B_after_restore":small(b[4]),"retained_filter_history_delta":55590}

def manifest(ids,req,process,payload,source,calls,terminal):
    need(type(process) is dict and set(process)=={"pid","start_utc","end_utc","elapsed_monotonic_ns","exit","stdout_sha256"},
         "F8CA_PROCESS_FIELDS")
    need(type(process["pid"]) is int and process["pid"]>0 and type(process["exit"]) is int and process["exit"]==0 and
         type(process["elapsed_monotonic_ns"]) is int and 0<process["elapsed_monotonic_ns"]<=17_000_000_000 and
         process["stdout_sha256"]==sha(payload["observed/summary.txt"]) and
         all(type(process[k]) is str and len(process[k])<=40 for k in ("start_utc","end_utc")),
         "F8CA_PROCESS_RECEIPT")
    start,end=(datetime.fromisoformat(process[k]) for k in ("start_utc","end_utc"))
    need(start.utcoffset() is not None and end.utcoffset() is not None and end>=start,"F8CA_PROCESS_TIME")
    return {"schema":MAN_SCHEMA,"mode":MODE,"profile":PROFILE,"recipe_id":RECIPE,**ids,"request":req,
        "request_sha256":sha(canon(req)),"pins":pins(),"fresh_run":True,"worker_executions":1,
        "control_origin":OLD_MODE,"physical_measurement":False,"physical_units":"UNKNOWN","transport":"NONE",
        "guest_rom_changed":False,"guest_mask_changed":False,"export_contains_rom":False,"whole_state_rollback":False,
        "allowed_device_write":False,"catalog_editable":False,"original_files_verified_unchanged_after":True,
        "treatment_kind":"ONE_FIXED_PRIVATE_DATA_READ_VIEW","source_qualification_matched_by_hash_only":True,
        "evidence":observed_summaries(source,calls),"terminal":terminal,"process":process,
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
        need(platform.system()=="Linux" and platform.machine()=="x86_64","F8CA_LINUX_X86_64_REQUIRED")
        self.root=Path(root)
        self.rom_path,self.mask_path=Path(rom),Path(mask)
        self.assets=Path(assets)
        self.source=snapshot(self.assets,self.rom_path,self.mask_path)
        self.worker=sealed(self.assets/"f8ca_vm_fixed",FILE_CAP,WORKER_SHA)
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
             sealed(p/"f8ca_vm_fixed",FILE_CAP,WORKER_SHA)==self.worker and
             sealed(p/"scenario.json",8192,SCENARIO_SHA)==self.source.cfg and
             sealed(p/"input_tape.csv",65536,TAPE_SHA)==self.source.tape and
             pins()["launcher_module_sha256"]==self.module_sha,"F8CA_RUNTIME_SOURCE_CHANGED")
        sealed(p/"qualification_receipt.json",65536,ORIGINAL_RECEIPT_SHA)
        sealed(p/"verify_m8_exact.py",128*1024,AUDITOR_SOURCE_SHA)
        for n,info in self.source.control_receipt["members"].items():
            sealed(p/"archived_control"/n,FILE_CAP,info["sha256"],info["bytes"])

    def request(self,end,body,retire_other=None):
        if end=="run":return self.run(body,retire_other)
        ids=ids_from(body)
        x=self.current
        need(x is not None and x.ids==ids,"F8CA_STALE_OR_FOREIGN_RUN")
        if end=="graph":return {**x.receipt,"graph_canonical":x.graph_bytes.decode("ascii")}
        if end=="export":return x.export_bytes
        if end=="release":
            self.close()
            return {"status":"released","mode":MODE,**ids}
        raise ValueError("F8CA_UNKNOWN_ROUTE")

    def run(self,body,retire_other=None):
        req=validate_request(body)
        nonce=req["request_nonce"]
        need(nonce not in self.used,"F8CA_REQUEST_REPLAY")
        need(len(self.used)<MAX_REQUESTS,"F8CA_REQUEST_SESSION_LIMIT")
        self.ensure_inputs()  # no roster switch or VM process for bad recipe, nonce or pin
        self.used.add(nonce)
        self.close()
        if retire_other:retire_other()
        q=self.source
        ids=fresh_ids()
        job=tempfile.TemporaryDirectory(dir=self.root,prefix="m405-f8ca-lesson-")
        try:
            root=Path(job.name)
            stage=root/"private";stage.mkdir(mode=0o700)
            native=root/"observed";native.mkdir(mode=0o700)
            for k,blob,mode in (("worker",self.worker,0o500),("rom",q.rom,0o400),
                                ("mask",q.mask,0o400),("tape",q.tape,0o400)):
                path=stage/k;write(path,blob);path.chmod(mode)
            argv=[str((stage/k).resolve()) for k in ("worker","rom","mask","tape")]
            argv.extend((str(native.resolve()),str(HORIZON),"fixed_view"))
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
            need(code==0,"F8CA_NATIVE_EXIT_NONZERO")
            for k,n,h,e in (("worker",FILE_CAP,WORKER_SHA,None),("rom",32768,ROM_SHA,32768),
                            ("mask",8192,MASK_SHA,8192),("tape",65536,TAPE_SHA,None)):
                sealed(stage/k,n,h,e)
            self.ensure_inputs()
            children=tuple(native.iterdir())
            need({f.name for f in children}==NAMES and all(stat.S_ISREG(f.lstat().st_mode) for f in children),
                "F8CA_NATIVE_FILE_TYPES_OR_ROLES")
            files={n:sealed(native/n,FILE_CAP) for n in NAMES}
            std=sealed(outpath,8192)
            need(std==files["summary.txt"],"F8CA_STDOUT_NOT_NATIVE_SUMMARY")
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
        "F8CA_DETACHED_RECIPE_RECEIPT_REQUIRED")
    ids=ids_from({k:external[k] for k in ID_PINS})
    data=sealed(zpath,ZIP_CAP)
    need(sha(data)==external["export_sha256"],"F8CA_EXTERNAL_EXPORT_SHA_MISMATCH")
    roles={"manifest.json","scenario.json","input_tape.csv","request.json","graph.json","worker.stdout",
           *("observed/"+n for n in NAMES)}
    with zipfile.ZipFile(io.BytesIO(data)) as z:
        info=z.infolist()
        need(len(info)==len(roles) and {i.filename for i in info}==roles,"F8CA_EXACT_EXPORT_ROLES")
        payload={}
        estimated=0
        for i in info:
            cap=FILE_CAP if i.filename.startswith("observed/") else 128*1024
            estimated+=i.file_size
            need(i.file_size<=cap and estimated<=33*1024*1024 and not stat.S_ISLNK(i.external_attr>>16)
                and not i.flag_bits&1 and i.compress_type in (zipfile.ZIP_DEFLATED,zipfile.ZIP_STORED),
                 "F8CA_BAD_EXPORT_FORMAT")
            with z.open(i) as f:p=f.read(cap+1)
            need(len(p)==i.file_size,"F8CA_EXPORT_MEMBER_LENGTH")
            payload[i.filename]=p
    mb=payload.pop("manifest.json")
    gb=payload["graph.json"]
    need(sha(mb)==external["manifest_sha256"] and sha(gb)==external["graph_sha256"],
        "F8CA_EXTERNAL_MANIFEST_OR_GRAPH_SHA_MISMATCH")
    m=parse(mb)
    need(type(m) is dict and m.get("files")==describe(payload),"F8CA_EXPORT_MEMBER_HASH_MISMATCH")
    req=validate_request(parse(payload["request.json"]))
    need(canon(req)==payload["request.json"] and req["request_nonce"]==external["request_nonce"],"F8CA_REQUEST_BINDING")
    q=snapshot(Path(assets),rom_path,mask_path)
    need(payload["scenario.json"]==q.cfg and payload["input_tape.csv"]==q.tape and
         payload["worker.stdout"]==payload["observed/summary.txt"],"F8CA_EXACT_SCENARIO_TAPE_STDOUT")
    files={n:payload["observed/"+n] for n in NAMES}
    calls,term=live_pair(q,files)
    need(gb==canon(graph(q,files,calls,ids)),"F8CA_NATIVE_GRAPH_RECONSTRUCTION")
    need(mb==canon(manifest(ids,req,m["process"],payload,q,calls,term)),"F8CA_NATIVE_MANIFEST_RECONSTRUCTION")
    need(external==receipt(ids,req,mb,gb,data),"F8CA_DETACHED_IDENTITIES")
    return {"status":"VERIFIED_HOST_F8CA_LESSON_ARCHIVE_REOPENED","new_run":False,"fresh_run":False,
        "physical_measurement":False,"recipe_id":RECIPE,"whole_state_rollback":False,"receipt":external,
        "evidence":observed_summaries(q,calls),"terminal":term}

def cli():
    p=argparse.ArgumentParser(description=__doc__)
    for opts in ("verify","trusted-receipt","rom","mask"):
        p.add_argument("--"+opts,type=Path,required=True)
    a=p.parse_args()
    print(canon(verify_bundle(a.verify,parse(sealed(a.trusted_receipt,16384)),a.rom,a.mask)).decode("ascii"),end="")
if __name__=="__main__":cli()
