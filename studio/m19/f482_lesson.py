"""Exact fixed F425/F482 private VM lesson, only through the existing Linux localhost host."""
from __future__ import annotations
import argparse
from dataclasses import dataclass
from datetime import datetime,timezone
import io
from pathlib import Path
import platform,re,resource,secrets,stat,subprocess,tempfile,time,types,zipfile
from f20a_lesson import need,sha,canon,parse,write,describe

HERE=Path(__file__).resolve().parent
ASSETS=HERE/"f482_material"
URI_PREFIX="/api/mvp03/f482-lesson/"
ROUTES=("run","graph","export","release")
PROFILE="B25_7951_F425_F482_CD66_D2_30_PRIVATE_VIEW_ONLY"
RECIPE="F425_F482_CD66_D2_30_READ_VIEW_V1"
MODE="FRESH_F482_VM_LESSON"
OLD_MODE="ARCHIVED_F482_QUALIFICATION_CONTROL"
SCOPE="ONE_FIXED_PRIVATE_DATA_READ_VIEW; NO_ECU; NEVER_EXPORT_ROM"
BASE_REQ={"schema":"motronic405-f482-lesson-request.v1","recipe_id":RECIPE,"profile":PROFILE,
          "map_id":"F425","row_index":5,"column_index":1,"expected_old_raw":66,"new_raw":67}
ID_PINS={"job_id":r"f482job-[0-9a-f]{32}","run_id":r"f482lessonrun-[0-9a-f]{32}","launcher_nonce":r"[0-9a-f]{48}"}
REC_SCHEMA="motronic405-f482-lesson-receipt.v1"
MAN_SCHEMA="motronic405-f482-lesson-manifest.v1"
GRAPH_SCHEMA="motronic405-f482-lesson-graph.v1"
REC_KEYS=frozenset(("schema","recipe_id","profile","mode",*ID_PINS,"request_nonce","manifest_sha256","graph_sha256","export_sha256"))
SERIES=("cell","q8","r20","publishedAD","consumedAD")
MAX_REQUESTS=64
ZIP_CAP=1024*1024
FS_CAP=3*1024*1024
TOTAL_CAP=8*1024*1024
HORIZON=7200003
INPUT_EVENTS=4613
ORIG_TAPE_SIZE=73195
ROM_SHA="57302f5be00760fae50a1a4e033a19ba7206b0709201f44d5e21f086f4536822"
MASK_SHA="5923ed1baf97bf52dcd9b01f62e9414239412af846ad310ae63c539a473e61b8"
TAPE_SHA="2b8a3db9e3339c1a85cd49ac5b6057bce3eac80b3a1aa60201700376ca65fc45"
WORKER_SHA="503b20ebf51950c12f95d2f62798cca2184774986e141c73601fba49a6514bf4"
M14_RAW_SHA="46a27a9cb3e91200e7e1a30afac321456d44d88a4bed3a744503eeb8c90dfa29"
M14_QUAL_SHA="58130cc5bc7ec06f77a8fcd77de7b71574947a370052137cf0b74211095b7c21"
M14_RECEIPT_SHA="3f86638d6916e79eca18528f53981573c653f22b039d4b6fc2f2c3214a6b9535"
M14_CHECKER_SHA="bdd36c096b856050d29bb9d554f4ffaa6854cddd7170eb1170eb721e25cb7353"
M13_RAW_SHA="6b1b1c52b4f4ff4923dece89e518f2ff6631002d2f062b4f8d9e61a211a1f093"
M13_RECEIPT_SHA="ae38674509fc4cb9c7be452c30581d184afb1bea04d4e8958d95a62be112b34b"
APP_ZIP_SHA="fd9e0259833da45e8bff2bc029fdba2505c96f37b1653eb207d3ba21bbd2956b"
APP_HOST_SHA="7aa85b15bd0a2a6f4e27326d63786e0ce4c644784c02b9e7db20fa7c9ada33c1"
ARCHIVE_LIBFILE="libfile_fde3_f-e1b6d5360c00819190cb38573383e5e8_95bc02ee52f081919164aa33f980b9a6"
ROLE_CAP={"native_steps.csv":FS_CAP,"native_access.csv":FS_CAP,"windows.csv":8192,
          "applied_inputs.csv":512*1024,"summary.txt":2048,"view_events.csv":4096,
          "view_reads.csv":8192,"ad_chain.csv":256*1024,"ad_compare_steps.csv":8192}
NAMES=frozenset(ROLE_CAP)
META_CAP={"manifest.json":128*1024,"graph.json":256*1024,"input_tape.csv":ORIG_TAPE_SIZE,
          "scenario.json":8192,"request.json":4096,"worker.stdout":8192}
SCENARIO=canon({"schema":"motronic405-f482-fixed-sensor-profile.v1","profile":PROFILE,"recipe_id":RECIPE,
    "origin":"M14_QUALIFICATION_EXACT_SENSOR_PREFIX","requested_model_tick":HORIZON,"input_tape_sha256":TAPE_SHA,
    "input_tape_events":INPUT_EVENTS,"uart_client":False,
    "adc0_raw_transitions":[{"tick":0,"raw":111},{"tick":5200000,"raw":300}]})
SCENARIO_SHA=sha(SCENARIO)
SOURCE_PINS={"rom_sha256":ROM_SHA,"mask_sha256":MASK_SHA,"worker_sha256":WORKER_SHA,"input_tape_sha256":TAPE_SHA,
    "scenario_sha256":SCENARIO_SHA,"qualification_raw_capture_sha256":M14_RAW_SHA,
    "qualification_witness_zip_sha256":M14_QUAL_SHA,"qualification_receipt_sha256":M14_RECEIPT_SHA,
    "qualification_verifier_sha256":M14_CHECKER_SHA,"historical_m13_capture_sha256":M13_RAW_SHA,
    "historical_m13_receipt_sha256":M13_RECEIPT_SHA,"stable_configurable_base_zip_sha256":APP_ZIP_SHA,
    "stable_configurable_base_host_sha256":APP_HOST_SHA}

def regex(p,x):return type(x) is str and re.fullmatch(p,x) is not None
def reg(p,limit,pin=None,length=None):
    p=Path(p);s=p.lstat()
    need(stat.S_ISREG(s.st_mode) and 0<s.st_size<=limit,"F482_FILE_TYPE_OR_SIZE:"+p.name)
    with p.open("rb") as f:b=f.read(limit+1)
    need(len(b)==s.st_size and (length is None or len(b)==length) and (pin is None or sha(b)==pin),
         "F482_PIN_OR_SIZE:"+p.name)
    return b

def validate_request(x):
    need(type(x) is dict and set(x)==set(BASE_REQ)|{"request_nonce"} and
         all(type(x[k]) is type(v) and x[k]==v for k,v in BASE_REQ.items()),"F482_EXACT_RECIPE_REQUIRED")
    need(regex(r"[0-9a-f]{32}",x["request_nonce"]),"F482_BAD_REQUEST_NONCE")
    return dict(x)

def ids_from(x):
    need(type(x) is dict and set(x)==set(ID_PINS) and all(regex(p,x[k]) for k,p in ID_PINS.items()),
         "F482_EXACT_RECIPE_IDS_REQUIRED")
    return dict(x)

def fresh_ids():
    return {"job_id":"f482job-"+secrets.token_hex(16),"run_id":"f482lessonrun-"+secrets.token_hex(16),
            "launcher_nonce":secrets.token_hex(24)}

def pins():
    return {**SOURCE_PINS,"launcher_module_sha256":sha(reg(HERE/"f482_lesson.py",128*1024))}

def checker_at(path):
    src=reg(path,128*1024,M14_CHECKER_SHA)
    mod=types.ModuleType("f482_m14_evidence_only")
    mod.__file__=str(path)
    exec(compile(src,"f482_m14_bound_checker.py","exec"),mod.__dict__)
    return mod

def native_set(data):
    need(set(data)==NAMES and sum(map(len,data.values()))<=TOTAL_CAP and
         all(0<len(b)<=ROLE_CAP[n] for n,b in data.items()),"F482_NATIVE_ROLE_SET_OR_LIMIT")

@dataclass
class Source:
    rom:bytes
    mask:bytes
    tape:bytes
    archived:dict
    control_receipt:dict
    reference_runs:tuple
    expected_b:dict
    checker:object
    captured_receipt:dict

def qualify(assets,checker):
    r=parse(reg(assets/"qualification_receipt.json",16384,M14_RECEIPT_SHA))
    need((r["schema"],r["status"],r["profile"],r["process_count"],r["requested_tick"],
          r["pinned_M13_capture_sha256"],r["pinned_M13_receipt_sha256"])==
         ("motronic405-f425-f482-private-view-pair-receipt.v1","CAPTURED_A_AND_B",PROFILE,2,HORIZON,
          M13_RAW_SHA,M13_RECEIPT_SHA) and r["scope"]==checker.SCOPE and r["target"]==checker.TARGET and
         set(r["M13_stock_native_parity_A"])==set(checker.R0) and
         all(v["matches_byte_for_byte"] is True and v["A_sha256"]==v["M13_sha256"] for v in r["M13_stock_native_parity_A"].values()),
         "F482_EXACT_QUALIFICATION_RECEIPT")
    a,b=r["runs"]
    need((a["case"],b["case"],a["mode"],b["mode"],a["exit_code"],b["exit_code"])==("A","B","stock","f482",0,0)
         and set(a["native"])==set(b["native"])==NAMES and a["terminal"]==b["terminal"]==checker.TERM and
         all(regex(r"f482run-[0-9a-f]{32}",x["run_id"]) for x in (a,b)) and a["run_id"]!=b["run_id"] and
         r["input_identity"]["worker"]["sha256"]==WORKER_SHA and r["input_identity"]["tape"]["sha256"]==TAPE_SHA,
         "F482_QUALIFICATION_SOURCE_LANES")
    return r,a,b

def snapshot(assets,rom_path,mask_path):
    assets=Path(assets)
    rom=reg(rom_path,32768,ROM_SHA,32768);mask=reg(mask_path,8192,MASK_SHA,8192)
    tape=reg(assets/"input_tape.csv",ORIG_TAPE_SIZE,TAPE_SHA,ORIG_TAPE_SIZE)
    need(tape.count(b"\n")==INPUT_EVENTS,"F482_SENSOR_TAPE_COUNT")
    chk=checker_at(assets/"qualified_native_checker.py")
    rc,a,b=qualify(assets,chk)
    archived={n:reg(assets/"archived_control"/n,ROLE_CAP[n],v["sha256"],v["bytes"]) for n,v in a["native"].items()}
    native_set(archived)
    need(describe(archived)==a["native"] and parse_summary(archived["summary.txt"])==chk.TERM and
         not chk.rd(archived["view_events.csv"]) and
         [x["mode"] for x in chk.rd(archived["view_reads.csv"])]==["STOCK_CONTROL"],
         "F482_ARCHIVED_A_ROLE_AND_STOCK_CONTROL")
    return Source(rom,mask,tape,archived,a,(a["run_id"],b["run_id"]),b["native"],chk,rc)

def parse_summary(text):
    fields={}
    for k,v in (x.split("=",1) for x in text.decode("ascii").split()):
        need(k not in fields,"F482_DUPLICATE_TERMINAL_FIELD")
        fields[k]=v
    return fields

def live_pair(source,files):
    native_set(files)
    p={"input_tape.csv":source.tape}
    p.update({"A/native/"+n:b for n,b in source.archived.items()})
    p.update({"B/native/"+n:b for n,b in files.items()})
    # Only the archive A payload is installed; sealed B qualification supplied only digest expectations.
    report=source.checker.content(p,source.rom,source.mask)
    lanes=report["lanes"]
    term=parse_summary(files["summary.txt"])
    need(term==source.checker.TERM and describe(files)==source.expected_b and
         tuple(lanes[k]["q8_math"]["r48"] for k in ("A","B"))==(17314,17501) and
         tuple(lanes[k]["AD"]["raw_new"] for k in ("A","B"))==(61,60) and
         report["later_stock"]["identical_step_rows"]==648 and report["later_stock"]["identical_access_rows"]==1876 and
         report["no_observed_E597_AF_PSW_OR_BRANCH_change"] is True,"F482_LIVE_OBSERVER_DETERMINISM_AND_CAUSAL_PAIR")
    brief={"requested_model_tick":HORIZON,"model_tick":int(term["terminal_tick"]),
        "overshoot":int(term["terminal_tick"])-HORIZON,"instruction_steps":int(term["steps"]),
        "input_tape_events_consumed":INPUT_EVENTS,"native_csv_row_counts":{"native_access.csv":int(term["access_rows"]),
          "native_steps.csv":int(term["step_rows"]),"view_reads.csv":1,"view_events.csv":2,
          "ad_chain.csv":3,"ad_compare_steps.csv":4},"guest_resets":int(term["guest_resets"]),
          "rom_bytes_unchanged":True,"mask_bytes_unchanged":True,"internal_uart_bytes":int(term["uart_output"]),
          "no_uart_client":True}
    return report,brief

def byte_source(data,prefix,member,row):
    return {"source_member":prefix+member,"source_line":int(row["seq"])+1,"source_sha256":sha(data[member]),
            "native_row":row}

def p(data,prefix,role,source_role,member,row,raw,call,axis):
    return {**byte_source(data,prefix,member,row),"cycle":int(row.get("tick",row.get("tick_before","-1"))),
        "pc":row.get("pc",row.get("exec_pc","")).upper(),"raw":raw,"role":role,"source_role":source_role,
        "call_id":call,"axis_d2":axis,"units":"RAW"}

def wrows(rows,a0,a1,pc=None):
    out=[z for z in rows if z["kind"]=="W" and z["cpu_addr"] in (a0,a1) and (pc is None or z["pc"]==pc)]
    need(len(out)==2 and [z["cpu_addr"] for z in out]==[a0,a1],"F482_GRAPH_NATIVE_WORD_BYTES")
    return out

def wv(xs,key="value_raw"):return sum(int(x[key])<<(8*i) for i,x in enumerate(xs))

def wpoint(d,xs,prefix,mode,role,call,axis):
    x=p(d,prefix,role,mode,"native_access.csv",xs[0],wv(xs),call,axis)
    x.update(native_byte_sources=[byte_source(d,prefix,"native_access.csv",z) for z in xs],
             previous_raw=wv(xs,"old_raw"),multi_byte_atomicity="NOT_CLAIMED")
    return x

def graph_lane(source,data,report,mode,rid):
    old=mode==OLD_MODE
    prefix="A/native/" if old else "observed/"
    who=report["lanes"]["A" if old else "B"]
    later=report["later_stock"]
    mem=source.checker.rd(data["native_access.csv"])
    keyed={int(x["seq"]):x for x in mem}
    step={int(x["step"]):x for x in source.checker.rd(data["native_steps.csv"])}
    series={k:[] for k in SERIES}
    def mp(k):return [z for z in mem if int(z["step"])==k and z["phase"]=="OP"]
    on=[keyed[449],keyed[2210],keyed[2233]]
    need([int(z["value_raw"]) for z in on]==[66 if old else 67,66,66] and
         [z["pc"] for z in on]==["36f0","3703","3722"],"F482_GRAPH_TRUE_SAME_CELL_REREADS")
    for i,z in enumerate(on):
        target=i==0
        x=p(data,prefix,"NATIVE_F482_TARGET_READ" if target else "LATER_NATIVE_STOCK_F482_REREAD",mode,
            "native_access.csv",z,int(z["value_raw"]),1 if target else 2,30 if target else 38)
        x.update(stock_raw=66,effective_raw=int(z["value_raw"]),
                 view_read_source=(byte_source(data,prefix,"view_reads.csv",who["view_read"]) if target and not old else None))
        series["cell"].append(x)
    for n,i,a in ((414827,1,30),(533608,2,38)):
        q=wpoint(data,wrows(mp(n),"48","49","36a2"),prefix,mode,"NATIVE_36A2_R48_Q8_8",i,a)
        need(q["raw"]==int(step[n]["r48_after"]),"F482_GRAPH_FULL_Q_SOURCE")
        series["q8"].append(q)
    for n,role,i,a in (
       (414831,"A3E6_AFTER_F425_SUBTRACTION",1,30),(414912,"A3E6_AFTER_SEPARATE_F337",1,30),
       (415148,"BD3D_FIRST_OVERWRITE_AFTER_AD_PUBLICATION",1,30),(533612,"LATER_A3E6_STOCK_F425",2,38),
       (533786,"LATER_A3E6_STOCK_F337",2,38)):
        series["r20"].append(wpoint(data,wrows(mp(n),"20","21"),prefix,mode,role,i,a))
    for n,i,a in ((814,1,30),(2804,2,38)):
        z=keyed[n];need(z["pc"]=="a386" and z["kind"]=="W" and z["cpu_addr"]=="ad","F482_GRAPH_AD_STORE")
        x=p(data,prefix,"A386_PUBLISHED_AD",mode,"native_access.csv",z,int(z["value_raw"]),i,a)
        x.update(previous_raw=int(z["old_raw"]))
        series["publishedAD"].append(x)
    z=who["E597_native_operands"][1]
    need(z["pc"]=="e597" and z["kind"]=="R" and z["cpu_addr"]=="ad","F482_GRAPH_E597_SOURCE")
    x=p(data,prefix,"E597_CONSUMED_AD_NO_OBSERVED_BRANCH_CHANGE",mode,"ad_chain.csv",z,int(z["value_raw"]),1,30)
    x.update(af_reference_raw=66,branch_effect_observed=False)
    series["consumedAD"].append(x)
    markers=[]
    for z in who["apply_restore"]:
        x=p(data,prefix,z["action"],mode,"view_events.csv",z,int(z["after_raw"]),1,30)
        x.update(before_raw=int(z["before_raw"]),after_raw=int(z["after_raw"]),
                 effective_view_differences=int(z["action"]=="APPLY"),guest_rom_differences=0,guest_mask_differences=0)
        markers.append(x)
    need(len(markers)==(0 if old else 2) and len(later["F482_read_B_twice_stock66"])==2,
         "F482_GRAPH_DISTINCT_RESTORE_AND_LATER_REREADS")
    return {"role":mode,"lane_id":rid,"fresh_run":not old,"series":series,"markers":markers,
            "record_count":3322,"next_record_count":1876,"terminal_tick":7200020}

def graph(source,files,proof,ids):
    a=graph_lane(source,source.archived,proof,OLD_MODE,source.control_receipt["run_id"])
    a.update(qualification_library_id=ARCHIVE_LIBFILE,qualification_zip_sha256=M14_QUAL_SHA,
             qualification_raw_capture_sha256=M14_RAW_SHA,qualification_receipt_sha256=M14_RECEIPT_SHA)
    b=graph_lane(source,files,proof,MODE,ids["run_id"])
    return {"schema":GRAPH_SCHEMA,"profile":PROFILE,"recipe_id":RECIPE,**ids,
       "time_basis":"MODEL_CYCLES","plot_policy":"SEPARATE_RUN_LANES_NO_CROSS_JOIN","physical_measurement":False,
       "physical_units":"UNKNOWN","whole_state_rollback":False,"guest_rom_changed":False,
       "same_cell_later_stock_reread_observed":True,"observed_E597_AF_PSW_or_branch_change":False,
       "series_keys":list(SERIES),"lanes":[a,b]}

def evidence(proof):
    def short(k):
        a=proof["lanes"][k]
        return {"q8_8":a["q8_math"]["r48"],"F425_return_raw_and_R20_entry_plus_sub":a["F425_R20"]["values_return_enter_plus_sub"],
             "separate_F337_raw_and_R20_entry_plus_sub":a["F337_R20"]["values_return_enter_plus_sub"],
             "published_AD_raw":a["AD"]["raw_new"],"R20_before_and_after_first_overwrite":
                [a["first_R20_overwrite"]["previous"],a["first_R20_overwrite"]["after"]],
             "AD_actual_E597_operand":int(a["E597_native_operands"][1]["value_raw"])}
    return {"map_id":"F425","row_index":5,"column_index":1,"cpu_addr_hex":"F482","target_call_id":1,
         "axis_cd":66,"axis_d2":30,"old_new_restored_effective_raw":[66,67,66],"required_effective_reads":1,
         "archived_A_target":short("A"),"fresh_B_target":short("B"),
         "q8_delta":187,"F425_return_raw_delta":1,"R20_first_subtraction_delta":-1,"published_AD_delta":-1,
         "later_stock_call_id":2,"later_stock_axis_d2":38,"later_stock_common_q8":17314,
         "later_stock_F482_reread_raw":[66,66],"later_stock_identical_cpu_rows":648,
         "later_stock_identical_access_rows":1876,"E597_observed_AF_PSW_or_branch_change":False}

def receipt(ids,req,mb,gb,data):
    return {"schema":REC_SCHEMA,"recipe_id":RECIPE,"profile":PROFILE,"mode":MODE,**ids,
        "request_nonce":req["request_nonce"],"manifest_sha256":sha(mb),"graph_sha256":sha(gb),"export_sha256":sha(data)}

def manifest(ids,req,process,payload,source,proof,term):
    need(type(process) is dict and set(process)=={"pid","start_utc","end_utc","elapsed_monotonic_ns","exit","stdout_sha256"} and
        type(process["pid"]) is int and process["pid"]>0 and type(process["exit"]) is int and process["exit"]==0 and
        type(process["elapsed_monotonic_ns"]) is int and 0<process["elapsed_monotonic_ns"]<=18_000_000_000 and
        process["stdout_sha256"]==sha(payload["observed/summary.txt"]) and
        all(type(process[k]) is str and len(process[k])<=40 for k in ("start_utc","end_utc")),
        "F482_PROCESS_EXACT_BOUND_RECEIPT")
    start,end=(datetime.fromisoformat(process[k]) for k in ("start_utc","end_utc"))
    need(start.utcoffset() is not None and end.utcoffset() is not None and end>=start,"F482_PROCESS_TIME_ZONE")
    need(ids["run_id"] not in source.reference_runs,"F482_QUALIFICATION_CANNOT_BE_FRESH")
    return {"schema":MAN_SCHEMA,"mode":MODE,"profile":PROFILE,"recipe_id":RECIPE,**ids,"request":req,
      "request_sha256":sha(canon(req)),"pins":pins(),"fresh_run":True,"worker_executions":1,
      "control_origin":OLD_MODE,"physical_measurement":False,"physical_units":"UNKNOWN","transport":"NONE",
      "guest_rom_changed":False,"guest_mask_changed":False,"export_contains_rom":False,"whole_state_rollback":False,
      "allowed_device_write":False,"catalog_editable":False,"original_files_verified_unchanged_after":True,
      "treatment_kind":"ONE_FIXED_PRIVATE_DATA_READ_VIEW","source_qualification_matched_by_hash_only":True,
      "scope":SCOPE,"evidence":evidence(proof),"terminal":term,"process":process,
      "file_roles":{"archived_control_exported":False,"fresh_native_prefix":"observed/"},"files":describe(payload)}

def outputs(source,files,req,ids,process,std):
    need(std==files["summary.txt"],"F482_WORKER_STDOUT_NOT_NATIVE_SUMMARY")
    proof,term=live_pair(source,files)
    gb=canon(graph(source,files,proof,ids))
    payload={**{"observed/"+n:b for n,b in files.items()},"scenario.json":SCENARIO,
             "input_tape.csv":source.tape,"request.json":canon(req),"graph.json":gb,"worker.stdout":std}
    m=manifest(ids,req,process,payload,source,proof,term)
    return payload,m,canon(m),gb

def packed(payload,mb):
    f={"manifest.json":mb,**payload}
    need(set(f)==set(META_CAP)|{"observed/"+n for n in NAMES},"F482_EXACT_EXPORT_ROLES")
    t=io.BytesIO()
    with zipfile.ZipFile(t,"w",compression=zipfile.ZIP_DEFLATED,compresslevel=9) as z:
        for n,b in sorted(f.items()):
            lim=ROLE_CAP[n.split("/",1)[1]] if n.startswith("observed/") else META_CAP[n]
            need(0<len(b)<=lim,"F482_EXPORT_ROLE_SIZE:"+n)
            zi=zipfile.ZipInfo(n,(1980,1,1,0,0,0));zi.create_system=3;zi.external_attr=0o100600<<16
            z.writestr(zi,b,compress_type=zipfile.ZIP_DEFLATED,compresslevel=9)
    out=t.getvalue()
    need(len(out)<=ZIP_CAP,"F482_EXPORT_ZIP_CAP")
    return out

def limits():
    for k,v in ((resource.RLIMIT_CPU,12),(resource.RLIMIT_AS,768*1024*1024),
               (resource.RLIMIT_FSIZE,FS_CAP),(resource.RLIMIT_CORE,0)):
        resource.setrlimit(k,(v,v))

@dataclass
class Active:
    temp:object
    ids:dict
    receipt:dict
    graph_bytes:bytes
    export_bytes:bytes

class Lesson:
    def __init__(self,root,rom,mask,assets=ASSETS):
        need(platform.system()=="Linux" and platform.machine()=="x86_64","F482_LINUX_X86_64_REQUIRED")
        self.root=Path(root)
        self.rom_path=Path(rom);self.mask_path=Path(mask);self.assets=Path(assets)
        self.source=snapshot(self.assets,self.rom_path,self.mask_path)
        self.worker=reg(self.assets/"f482_fixed_observer",FS_CAP,WORKER_SHA)
        self.launch_sha=pins()["launcher_module_sha256"]
        self.used=set();self.current=None

    def close(self):
        current,self.current=self.current,None
        if current:current.temp.cleanup()

    def ensure_inputs(self):
        s=self.source;p=self.assets
        need(reg(self.rom_path,32768,ROM_SHA,32768)==s.rom and
             reg(self.mask_path,8192,MASK_SHA,8192)==s.mask and
             reg(p/"input_tape.csv",ORIG_TAPE_SIZE,TAPE_SHA,ORIG_TAPE_SIZE)==s.tape and
             reg(p/"f482_fixed_observer",FS_CAP,WORKER_SHA)==self.worker and
             pins()["launcher_module_sha256"]==self.launch_sha,"F482_RUNTIME_SOURCE_CHANGED")
        reg(p/"qualification_receipt.json",16384,M14_RECEIPT_SHA)
        reg(p/"qualified_native_checker.py",128*1024,M14_CHECKER_SHA)
        for n,v in s.control_receipt["native"].items():
            reg(p/"archived_control"/n,ROLE_CAP[n],v["sha256"],v["bytes"])

    def request(self,end,body,retire_other=None):
        if end=="run":return self.run(body,retire_other)
        need(end in ("graph","export","release"),"F482_UNKNOWN_ROUTE")
        ids=ids_from(body)
        z=self.current
        need(z is not None and z.ids==ids,"F482_STALE_OR_FOREIGN_RUN")
        if end=="graph":return {**z.receipt,"graph_canonical":z.graph_bytes.decode("ascii")}
        if end=="export":return z.export_bytes
        self.close()
        return {"status":"released","mode":MODE,**ids}

    def run(self,body,retire_other=None):
        req=validate_request(body);nonce=req["request_nonce"]
        need(nonce not in self.used,"F482_REQUEST_REPLAY")
        need(len(self.used)<MAX_REQUESTS,"F482_REQUEST_SESSION_LIMIT")
        # No slot change and no nonce consumption when request, assets, or staging fail.
        self.ensure_inputs();s=self.source;ids=fresh_ids()
        job=tempfile.TemporaryDirectory(dir=self.root,prefix="m405-f482-lesson-")
        try:
            root=Path(job.name);stage=root/"private";stage.mkdir(mode=0o700)
            native=root/"observed"
            parts=(("worker",self.worker,0o500),("rom",s.rom,0o400),
                   ("mask",s.mask,0o400),("tape",s.tape,0o400))
            for n,blob,mode in parts:
                q=stage/n;write(q,blob);q.chmod(mode)
            arg=[str((stage/n).resolve()) for n,_,_ in parts]+[str(native.resolve()),"f482"]
            self.ensure_inputs()
            # After complete preflight; caller must not pass a callback that silently closes a paused lab.
            if retire_other is not None:retire_other()
            self.close();self.used.add(nonce)
            stdout=root/"worker.stdout"
            start=datetime.now(timezone.utc).isoformat();t0=time.monotonic_ns()
            with stdout.open("xb") as out:
                with subprocess.Popen(arg,cwd=stage,stdin=subprocess.DEVNULL,stdout=out,stderr=subprocess.STDOUT,
                     close_fds=True,start_new_session=True,preexec_fn=limits,env={"LANG":"C","LC_ALL":"C"}) as child:
                    pid=child.pid
                    try:code=child.wait(timeout=16)
                    except subprocess.TimeoutExpired:
                        child.kill();child.wait();raise
            elapsed=time.monotonic_ns()-t0;end=datetime.now(timezone.utc).isoformat()
            need(code==0,"F482_NATIVE_EXIT_NONZERO")
            for n,blob,_ in parts:reg(stage/n,len(blob),sha(blob),len(blob))
            self.ensure_inputs()
            children=tuple(native.iterdir())
            need({x.name for x in children}==NAMES and all(stat.S_ISREG(x.lstat().st_mode) for x in children),
                 "F482_NATIVE_FILE_TYPES_OR_ROLES")
            files={n:reg(native/n,ROLE_CAP[n]) for n in NAMES}
            std=reg(stdout,8192)
            proc={"pid":pid,"start_utc":start,"end_utc":end,"elapsed_monotonic_ns":elapsed,"exit":code,"stdout_sha256":sha(std)}
            payload,m,mb,gb=outputs(s,files,req,ids,proc,std)
            export=packed(payload,mb);rec=receipt(ids,req,mb,gb,export)
            write(root/"launcher_receipt.json",canon(rec))
            self.current=Active(job,ids,rec,gb,export)
            return {**rec,"manifest":m,"manifest_canonical":mb.decode("ascii"),"scope":SCOPE}
        except BaseException:
            job.cleanup();raise

def verify_bundle(zpath,external,rom_path,mask_path,assets=ASSETS):
    need(type(external) is dict and set(external)==REC_KEYS and
         tuple(external[k] for k in ("schema","mode","profile","recipe_id"))==(REC_SCHEMA,MODE,PROFILE,RECIPE) and
         regex("[0-9a-f]{32}",external["request_nonce"]) and
         all(regex("[0-9a-f]{64}",external[k]) for k in ("manifest_sha256","graph_sha256","export_sha256")),
         "F482_DETACHED_RECIPE_RECEIPT_REQUIRED")
    ids=ids_from({k:external[k] for k in ID_PINS})
    export=reg(zpath,ZIP_CAP)
    need(sha(export)==external["export_sha256"],"F482_EXTERNAL_EXPORT_SHA_MISMATCH")
    role_caps={**META_CAP,**{"observed/"+n:c for n,c in ROLE_CAP.items()}}
    payload={}
    with zipfile.ZipFile(io.BytesIO(export)) as z:
        roles=z.infolist()
        need(len(roles)==len(role_caps) and {i.filename for i in roles}==set(role_caps),"F482_EXACT_EXPORT_ROLES")
        need(0<sum(i.file_size for i in roles)<=TOTAL_CAP,"F482_BOUNDED_EXPORT_UNCOMPRESSED")
        for i in roles:
            cap=role_caps[i.filename]
            need(0<i.file_size<=cap and not stat.S_ISLNK(i.external_attr>>16) and not i.flag_bits&1 and
                 i.compress_type in (zipfile.ZIP_DEFLATED,zipfile.ZIP_STORED),"F482_BAD_EXPORT_FORMAT")
            with z.open(i) as f:b=f.read(cap+1)
            need(len(b)==i.file_size,"F482_EXPORT_MEMBER_LENGTH")
            payload[i.filename]=b
    mb=payload.pop("manifest.json");gb=payload["graph.json"]
    need(sha(mb)==external["manifest_sha256"] and sha(gb)==external["graph_sha256"],
         "F482_EXTERNAL_MANIFEST_OR_GRAPH_SHA_MISMATCH")
    m=parse(mb)
    need(type(m) is dict and m.get("files")==describe(payload),"F482_EXPORT_MEMBER_HASH_MISMATCH")
    req=validate_request(parse(payload["request.json"]))
    need(payload["request.json"]==canon(req) and req["request_nonce"]==external["request_nonce"],
         "F482_CLOSED_REQUEST_BINDING")
    s=snapshot(Path(assets),rom_path,mask_path)
    need(payload["scenario.json"]==SCENARIO and payload["input_tape.csv"]==s.tape and
         payload["worker.stdout"]==payload["observed/summary.txt"],"F482_EXACT_SCENARIO_TAPE_STDOUT")
    files={n:payload["observed/"+n] for n in NAMES}
    rp,wm,wmb,wgb=outputs(s,files,req,ids,m.get("process"),payload["worker.stdout"])
    need(gb==wgb,"F482_NATIVE_GRAPH_RECONSTRUCTION")
    need(payload==rp and mb==wmb,"F482_NATIVE_MANIFEST_RECONSTRUCTION")
    need(external==receipt(ids,req,mb,gb,export),"F482_DETACHED_IDENTITIES")
    return {"status":"VERIFIED_HOST_F482_LESSON_ARCHIVE_REOPENED","new_run":False,"fresh_run":False,
      "physical_measurement":False,"recipe_id":RECIPE,"whole_state_rollback":False,"receipt":external,
      "evidence":wm["evidence"],"terminal":wm["terminal"]}

def cli():
    q=argparse.ArgumentParser(description=__doc__)
    for n in ("verify","trusted-receipt","rom","mask"):q.add_argument("--"+n,type=Path,required=True)
    a=q.parse_args()
    out=verify_bundle(a.verify,parse(reg(a.trusted_receipt,16384)),a.rom,a.mask)
    print(canon(out).decode("ascii"),end="")
if __name__=="__main__":cli()
