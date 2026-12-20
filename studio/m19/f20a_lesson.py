"""One fixed, model-only F20A lesson, embedded in the existing local MVP03 host.
There is no supplied address, generic writer, device IO, transport, or BIN output.
"""
from __future__ import annotations
import argparse
from dataclasses import dataclass
import hashlib
import io
import json
from pathlib import Path
import platform
import re
import resource
import secrets
import stat
import subprocess
import tempfile
import time
from datetime import datetime, timezone
import types
import zipfile

HERE=Path(__file__).resolve().parent
ASSETS=HERE/"f20a_material"
PROFILE="B25_7951_F20A_CALL33_VM_ONLY"
MODE="FRESH_F20A_VM_LESSON"
OLD_MODE="ARCHIVED_F20A_QUALIFICATION_CONTROL"
REQ_SCHEMA="motronic405-f20a-lesson-request.v1"
REC_SCHEMA="motronic405-f20a-lesson-receipt.v1"
M_SCHEMA="motronic405-f20a-lesson-manifest.v1"
G_SCHEMA="motronic405-f20a-lesson-graph.v1"
URI_PREFIX="/api/mvp03/f20a-lesson/"
ROUTES=("run","graph","export","release")
MAX_REQUESTS=64
ROM_SHA="57302f5be00760fae50a1a4e033a19ba7206b0709201f44d5e21f086f4536822"
MASK_SHA="5923ed1baf97bf52dcd9b01f62e9414239412af846ad310ae63c539a473e61b8"
WORKER_SHA="c8d428dca36c036c26e8546e168f307450a45bbf4de107d5c7f76c398a627cb4"
TAPE_SHA="aca734a2da6c0c5f12b56b9bf787ec0dc6c7c0c116a029734afc8ea21225cde2"
SCENARIO_SHA="06b506c39856141e0244eed6055dcc5a602d0f4a3c46fda816302ed952c4e973"
PROOF_SHA="ce5ac50cb1bfc79bf68eb359c629135ad0fcd5babd9a65390e1da3d38c69328e"
ARCHIVE_RECEIPT_SHA="9204568603bb1e58bbbc695535e092b015aed0a793c8b5cfc244ee88317ecb0c"
AUDITOR_SHA="96adbee5bd9011f23a03468212c72c2509d11fb530344cdb20c5b81d475014e0"
ORIGIN_MERGED_SHA="c49377083c1304e367985cfe9df89e76dca50133de53fbb368cbfe8ec7140ea7"
FILE_CAP=4*1024*1024
ZIP_CAP=8*1024*1024
HORIZON=8164539
BASE_REQ={"schema":REQ_SCHEMA,"profile":PROFILE,"map_id":"F20A","row_index":2,
          "column_index":3,"expected_old_raw":85,"new_raw":86}
ID_PINS={"job_id":r"f20ajob-[0-9a-f]{32}","run_id":r"f20arun-[0-9a-f]{32}",
         "launcher_nonce":r"[0-9a-f]{48}"}
SHA_RE=r"[0-9a-f]{64}"
NATIVE_FILES={"adc_conversions.csv","adc_lifecycle.csv","adc_ram_access.csv","adc_result_reads.csv",
              "bus_outputs.csv","diagnostics.csv","engine_status.csv","exchange.csv","maps.csv","speed.csv","summary.txt",
              "trace.csv","fallback_io.csv","map_reads.csv","map_calls.csv","vm_transactions.csv"}
ARCHIVE_LIBFILE="libfile_fde3_f-d935641894d88191921eaa663ae4067b_95bc02ee52f081919164aa33f980b9a6"

def need(ok,why):
    if not ok:raise ValueError(why)

def sha(b):return hashlib.sha256(b).hexdigest()
def canon(o):return (json.dumps(o,sort_keys=True,separators=(",",":"),ensure_ascii=True,allow_nan=False)+"\n").encode("ascii")

def duplicate_free(items):
    d={}
    for k,v in items:
        need(k not in d,"DUPLICATE_JSON")
        d[k]=v
    return d

def parse(b):
    return json.loads(b.decode("utf-8"),object_pairs_hook=duplicate_free,
                      parse_constant=lambda _:need(False,"NONFINITE_JSON"))

def sealed(path,size,pin=None,length=None):
    with Path(path).open("rb") as f:b=f.read(size+1)
    need(len(b)<=size and (length is None or len(b)==length) and (pin is None or sha(b)==pin),"PIN_OR_SIZE:"+Path(path).name)
    return b

def write(p,b):
    with p.open("xb") as f:f.write(b)

def describe(files):
    return {k:{"bytes":len(b),"sha256":sha(b)} for k,b in sorted(files.items())}

def validate_request(x):
    need(type(x) is dict and set(x)==set(BASE_REQ)|{"request_nonce"} and all(
        type(x[k]) is type(v) and x[k]==v for k,v in BASE_REQ.items()),"LESSON_EXACT_ALLOWED_REQUEST_REQUIRED")
    n=x["request_nonce"]
    need(type(n) is str and re.fullmatch(r"[0-9a-f]{32}",n),"LESSON_BAD_REQUEST_NONCE")
    return dict(x)

def check_ids(x):
    need(type(x) is dict and set(x)==set(ID_PINS) and all(
       type(x[k]) is str and re.fullmatch(p,x[k]) for k,p in ID_PINS.items()),"LESSON_EXACT_IDS_REQUIRED")
    return dict(x)

def new_ids():
    return {"job_id":"f20ajob-"+secrets.token_hex(16),"run_id":"f20arun-"+secrets.token_hex(16),
            "launcher_nonce":secrets.token_hex(24)}

def info_pins():
    return {"rom_sha256":ROM_SHA,"mask_sha256":MASK_SHA,"worker_sha256":WORKER_SHA,
            "scenario_sha256":SCENARIO_SHA,"input_tape_sha256":TAPE_SHA,
            "qualification_zip_sha256":PROOF_SHA,"qualification_auditor_sha256":AUDITOR_SHA,
            "launcher_module_sha256":sha(sealed(Path(__file__).resolve(),128*1024)),
            "upstream_merged_zip_sha256":ORIGIN_MERGED_SHA}

def load_checker(assets):
    src=assets/"verify_experiment.py"
    b=sealed(src,128*1024,AUDITOR_SHA)
    ns=types.ModuleType("m405_exact_qualification_checker")
    ns.__file__=str(src)
    exec(compile(b,"m405_exact_qualification_checker.py","exec"),ns.__dict__)
    return ns

def verify_no_partial(files):
    need(set(files)==NATIVE_FILES and sum(map(len,files.values()))<=32*1024*1024,
         "LESSON_NATIVE_MEMBER_SET_OR_TOTAL")

def snapshot(assets,rom_path,mask_path):
    checker=load_checker(assets)
    rb=sealed(rom_path,32768,ROM_SHA,32768)
    mb=sealed(mask_path,8192,MASK_SHA,8192)
    tape=sealed(assets/"input_tape.csv",65536,TAPE_SHA)
    config=sealed(assets/"scenario.json",16384,SCENARIO_SHA)
    n=tape.count(b"\n")
    need(n==3542,"LESSON_FIXED_TAPE_COUNT")
    old=sealed(assets/"qualification_launch_receipts.json",65536,ARCHIVE_RECEIPT_SHA)
    ledger=parse(old)
    rows=[v for v in ledger["runs"] if v["label"]=="A"]
    need(len(rows)==1 and rows[0]["exit"]==0 and rows[0]["mode"]=="read_only" and rows[0]["worker_sha256"]==WORKER_SHA,
         "LESSON_ARCHIVED_CONTROL_SCOPE")
    a=rows[0]
    abase={name:sealed(assets/"archived_control"/name,FILE_CAP,a["files"][name]["sha256"],
                        a["files"][name]["bytes"]) for name in NATIVE_FILES}
    verify_no_partial(abase)
    need(describe(abase)==a["files"],"LESSON_ARCHIVED_CONTROL_MEMBER_SET")
    evidence=checker.audit(abase,"A",rb,mb,n)
    return checker,rb,mb,config,tape,a,abase,evidence

def limits():
    for k,v in ((resource.RLIMIT_CPU,12),(resource.RLIMIT_AS,768*1024*1024),
               (resource.RLIMIT_FSIZE,FILE_CAP),(resource.RLIMIT_CORE,0)):
        resource.setrlimit(k,(v,v))

def read_capture(directory):
    need({x.name for x in directory.iterdir()}==NATIVE_FILES and
         all(stat.S_ISREG(x.lstat().st_mode) for x in directory.iterdir()),"LESSON_NATIVE_FILE_TYPES")
    files={k:sealed(directory/k,FILE_CAP) for k in NATIVE_FILES}
    verify_no_partial(files)
    return files

def audit_pair(checker,base,latest,base_evidence,rom,mask,tape):
    verify_no_partial(latest)
    out=checker.audit(latest,"B",rom,mask,tape.count(b"\n"))
    arms=2907092
    pre={}
    for name,key in (("map_reads.csv","tick"),("map_calls.csv","tick"),("fallback_io.csv","tick"),
                     ("adc_lifecycle.csv","cycle"),("adc_ram_access.csv","cycle"),
                     ("adc_result_reads.csv","cycle"),("trace.csv","cycles")):
        a=[r for r in checker.csvread(base[name],name) if int(r[key])<arms]
        b=[r for r in checker.csvread(latest[name],name) if int(r[key])<arms]
        need(a==b,"LESSON_CONTROL_MISMATCH_BEFORE_APPLY:"+name)
        pre[name]=len(a)
    need(out["target"]["summary"]["observed_raw_q8"]==22688 and
         base_evidence["target"]["summary"]["observed_raw_q8"]==22456 and
         out["matched_inputs_after_restore"]["observed_raw_q8"]==22456,
         "LESSON_RECEIPT_CONTROL_TREATMENT_RESTORE")
    return out,pre

def filtered(checker,files,name,fn):
    return [(i,x) for i,x in enumerate(checker.csvread(files[name],name),2) if fn(x)]

def node(files,name,line,row,value,field):
    return {"cycle":int(row.get("tick",row.get("cycle","0"))),
            "pc":row["pc"].upper(),"raw":value,"role":field,
            "source_member":"observed/"+name,"source_line":line,"source_sha256":sha(files[name]),
            "native_row":row,"units":"RAW"}

def lane(checker,files,report,kind,key):
    picked={}
    for line,r in filtered(checker,files,"map_calls.csv",lambda x:x["call_id"] in ("33","35")):
        cid=r["call_id"];phase=r["phase"]
        if cid=="33" and phase=="STORE_4663":
            picked["q8"]=[node(files,"map_calls.csv",line,r,int(r["q8_8"]),"F20A_Q8_8")]
            picked["4663"]=[node(files,"map_calls.csv",line,r,int(r["ram4663"]),"STORE_4663")]
        if cid=="33" and phase=="STORE_44CC":
            picked["44cc"]=[node(files,"map_calls.csv",line,r,int(r["ram44cc"]),"STORE_44CC")]
        if cid=="35" and phase=="STORE_4663":
            picked["q8"].append(node(files,"map_calls.csv",line,r,int(r["q8_8"]),"SAME_INPUT_AFTER_RESTORE")
             if kind==MODE else node(files,"map_calls.csv",line,r,int(r["q8_8"]),"ARCHIVED_SAME_INPUT_REFERENCE"))
    target=lambda r:r["cpu_addr"]=="f22c" and r["call_id"] in ("33","35")
    picked["cell"]=[node(files,"map_reads.csv",line,r,int(r["raw"]),"NATIVE_READ_F22C")
                    for line,r in filtered(checker,files,"map_reads.csv",target)]
    fb=filtered(checker,files,"fallback_io.csv",lambda r:r in report["target"]["fallback_reads_44cc"])
    r8=filtered(checker,files,"adc_ram_access.csv",lambda r:r in report["target"]["r8c_store"])
    for dst,name,seq,field,v in (
            ("fallback","fallback_io.csv",fb,"READ_44CC_E0B6","raw"),
            ("r8c","adc_ram_access.csv",r8,"STORE_R8C_E0C1","value")):
        need(len(seq)==2,"LESSON_FALLBACK_BYTE_PAIR")
        low,high=seq
        p=node(files,name,low[0],low[1],int(low[1][v])+256*int(high[1][v]),field)
        p.update(partner_source_line=high[0],partner_native_row=high[1],pair_atomicity="UNKNOWN")
        picked[dst]=[p]
    marks=[]
    for line,row in filtered(checker,files,"vm_transactions.csv",lambda _:True):
        p=node(files,"vm_transactions.csv",line,row,int(row["after"]),row["phase"])
        p.update(before_raw=int(row["before"]),after_raw=int(row["after"]),rom_delta_bytes=int(row["rom_delta_bytes"]))
        marks.append(p)
    need((kind==MODE and len(marks)==2) or (kind==OLD_MODE and not marks),"LESSON_MARKER_SCOPE")
    return {"role":kind,"lane_id":key,"record_count":report["observed_byte_reads"],
            "terminal_tick":report["terminal"]["terminal_tick"],"series":picked,"markers":marks}

def graph(checker,base,base_receipt,base_evidence,files,treat,ids):
    ar=lane(checker,base,base_evidence,OLD_MODE,"archived-control-"+base_receipt["launcher_nonce"])
    ar.update(qualification_zip_sha256=PROOF_SHA,qualification_receipt_sha256=ARCHIVE_RECEIPT_SHA,
              qualification_library_id=ARCHIVE_LIBFILE)
    live=lane(checker,files,treat,MODE,ids["run_id"])
    return {"schema":G_SCHEMA,"profile":PROFILE,**ids,"time_basis":"MODEL_CYCLES",
            "plot_policy":"TWO_SEPARATE_RUN_LANES; NO_INTERPOLATION; NO_CROSS_RUN_JOIN",
            "physical_measurement":False,"whole_state_rollback":False,
            "series_keys":["cell","q8","4663","44cc","fallback","r8c"],
            "lanes":[ar,live]}

def expected_receipt(ids,request,manifest_bytes,graph_bytes,export_bytes):
    return {"schema":REC_SCHEMA,"mode":MODE,"profile":PROFILE,**ids,
            "request_nonce":request["request_nonce"],"manifest_sha256":sha(manifest_bytes),
            "graph_sha256":sha(graph_bytes),"export_sha256":sha(export_bytes)}

def make_manifest(ids,req,launcher,files,calibration,pre):
    need(set(launcher)=={"pid","start_utc","end_utc","elapsed_monotonic_ns","exit","stdout_sha256"},
         "LESSON_PROCESS_RECEIPT_FIELDS")
    need(type(launcher["pid"]) is int and launcher["pid"]>0 and launcher["exit"]==0
         and 0<launcher["elapsed_monotonic_ns"]<=17_000_000_000
         and re.fullmatch(SHA_RE,launcher["stdout_sha256"])
         and launcher["stdout_sha256"]==sha(files["observed/summary.txt"]),
         "LESSON_PROCESS_RECEIPT_INVALID")
    need(all(type(launcher[k]) is str and len(launcher[k])<=40 for k in ("start_utc","end_utc")),
         "LESSON_PROCESS_RECEIPT_TIME")
    return {"schema":M_SCHEMA,"mode":MODE,"profile":PROFILE,**ids,
            "request":req,"request_sha256":sha(canon(req)),"pins":info_pins(),
            "physical_measurement":False,"transport":"NONE","one_cell_temporarily_changed":True,
            "original_files_verified_unchanged_after":True,
            "export_contains_rom":False,"whole_state_rollback":False,
            "control_origin":OLD_MODE,"native_post_restore_rom_check":"PASS",
            "comparison_target":calibration["target"]["summary"],
            "matched_input_after_restore":calibration["matched_inputs_after_restore"],
            "terminal":calibration["terminal"],"pre_apply_prefixes_matched":pre,
            "process":launcher,"files":describe(files)}

def pack(p,files,mb):
    with zipfile.ZipFile(p,"x") as z:
        for k,b in sorted({**files,"manifest.json":mb}.items()):
            i=zipfile.ZipInfo(k,(1980,1,1,0,0,0));i.create_system=3;i.external_attr=0o100600<<16
            z.writestr(i,b,compress_type=zipfile.ZIP_DEFLATED,compresslevel=6)

@dataclass
class Active:
    temp:object
    ids:dict
    receipt:dict
    graph_bytes:bytes
    export_bytes:bytes

class Lesson:
    """Synchronous, one job at a time; constructed only inside accepted localhost server."""
    def __init__(self,root,rom,mask,assets=ASSETS):
        need(platform.system()=="Linux" and platform.machine()=="x86_64","QUALIFIED_LESSON_LINUX_AMD64")
        self.root=Path(root)
        self.orig_rom,self.orig_mask=Path(rom),Path(mask)
        self.assets=Path(assets)
        (self.checker,self.rom,self.mask,self.config,self.tape,self.old_receipt,self.base,self.old_evidence)=snapshot(
            self.assets,self.orig_rom,self.orig_mask)
        self.launcher_sha=info_pins()["launcher_module_sha256"]
        self.worker_bytes=sealed(self.assets/"map_qualified",FILE_CAP,WORKER_SHA)
        self.current=None
        self.used=set()
    def close(self):
        x=self.current;self.current=None
        if x:x.temp.cleanup()
    def ensure_inputs(self):
        need(sealed(self.orig_rom,32768,ROM_SHA,32768)==self.rom and
             sealed(self.orig_mask,8192,MASK_SHA,8192)==self.mask,
             "LESSON_INPUT_ROMS_CHANGED")
        need(sealed(self.assets/"map_qualified",FILE_CAP,WORKER_SHA)==self.worker_bytes and
             sealed(self.assets/"input_tape.csv",65536,TAPE_SHA)==self.tape and
             sealed(self.assets/"scenario.json",16384,SCENARIO_SHA)==self.config and
             info_pins()["launcher_module_sha256"]==self.launcher_sha,
             "LESSON_STAGED_SOURCE_OR_PROFILE_CHANGED")
    def run(self,body,retire_other=None):
        req=validate_request(body)
        wanted=req["request_nonce"]
        need(wanted not in self.used,"LESSON_REQUEST_REPLAY")
        need(len(self.used)<MAX_REQUESTS,"LESSON_REQUEST_SESSION_LIMIT")
        self.ensure_inputs()
        # A shape/auth/pin rejection never attempts a VM. Once a valid new
        # request is accepted, all former live handles are invalidated.
        self.used.add(wanted);self.close()
        if retire_other:retire_other()
        job=tempfile.TemporaryDirectory(dir=self.root,prefix="m405-f20a-lesson-")
        ids=new_ids()
        try:
            root=Path(job.name)
            stage=root/"private";stage.mkdir(mode=0o700)
            native=root/"observed";native.mkdir(mode=0o700)
            for name,b,mode in (("worker",self.worker_bytes,0o500),("rom",self.rom,0o400),
                                ("mask",self.mask,0o400),("input_tape",self.tape,0o400)):
                p=stage/name;write(p,b);p.chmod(mode)
            cmd=[str((stage/k).resolve()) for k in ("worker","rom","mask","input_tape")]
            cmd.extend((str(native.resolve()),str(HORIZON),"one_cell"))
            stdout_path=root/"worker.stdout"
            start=datetime.now(timezone.utc).isoformat();ns=time.monotonic_ns()
            with stdout_path.open("xb") as stdout:
                with subprocess.Popen(cmd,cwd=stage,stdin=subprocess.DEVNULL,stdout=stdout,stderr=subprocess.STDOUT,
                        preexec_fn=limits,start_new_session=True,close_fds=True,env={"LANG":"C","LC_ALL":"C"}) as p:
                    pid=p.pid
                    try:code=p.wait(timeout=16)
                    except subprocess.TimeoutExpired:
                        p.kill();p.wait();raise
            elapsed=time.monotonic_ns()-ns;finish=datetime.now(timezone.utc).isoformat()
            need(code==0,"LESSON_NATIVE_EXIT_NONZERO")
            for k,size,pin in (("worker",FILE_CAP,WORKER_SHA),("rom",32768,ROM_SHA),("mask",8192,MASK_SHA),
                               ("input_tape",65536,TAPE_SHA)):
                sealed(stage/k,size,pin)
            self.ensure_inputs()
            files=read_capture(native)
            std=sealed(stdout_path,8192)
            need(std==files["summary.txt"],"LESSON_STDOUT_NOT_EXACT_NATIVE_SUMMARY")
            proof,pre=audit_pair(self.checker,self.base,files,self.old_evidence,self.rom,self.mask,self.tape)
            g=graph(self.checker,self.base,self.old_receipt,self.old_evidence,files,proof,ids)
            gb=canon(g)
            launch={"pid":pid,"start_utc":start,"end_utc":finish,"elapsed_monotonic_ns":elapsed,
                    "exit":code,"stdout_sha256":sha(std)}
            content={**{"observed/"+k:b for k,b in files.items()},
                     "scenario.json":self.config,"input_tape.csv":self.tape,"request.json":canon(req),
                     "graph.json":gb,"worker.stdout":std}
            m=make_manifest(ids,req,launch,content,proof,pre);mb=canon(m)
            out=root/"capture.zip";pack(out,content,mb)
            data=sealed(out,ZIP_CAP)
            receipt=expected_receipt(ids,req,mb,gb,data)
            self.current=Active(job,ids,receipt,gb,data)
            return {**receipt,"manifest":m,"manifest_canonical":mb.decode("ascii"),
                    "scope":"ONE_STAGED_PRIVATE_VM_CELL; NO_ECU; NEVER_EXPORT_ROM"}
        except BaseException:
            job.cleanup();raise
    def request(self,endpoint,p,retire_other=None):
        if endpoint=="run":return self.run(p,retire_other)
        ids=check_ids(p);x=self.current
        need(x is not None and x.ids==ids,"LESSON_STALE_OR_FOREIGN_RUN")
        if endpoint=="graph":return {**x.receipt,"graph_canonical":x.graph_bytes.decode("ascii")}
        if endpoint=="export":return x.export_bytes
        if endpoint=="release":
            self.close()
            return {"status":"released","mode":MODE,**ids}
        raise ValueError("LESSON_UNKNOWN_COMMAND")

def verify_bundle(zpath,expected,rom,mask,assets=ASSETS):
    need(type(expected) is dict and set(expected)=={"schema","mode","profile",*ID_PINS,
         "request_nonce","manifest_sha256","graph_sha256","export_sha256"} and
         expected["schema"]==REC_SCHEMA and expected["mode"]==MODE and expected["profile"]==PROFILE
         and all(type(expected[k]) is str and re.fullmatch(SHA_RE,expected[k])
          for k in ("manifest_sha256","graph_sha256","export_sha256")),
         "LESSON_EXTERNAL_RECEIPT_REQUIRED")
    ids=check_ids({k:expected[k] for k in ID_PINS})
    data=sealed(Path(zpath),ZIP_CAP)
    need(sha(data)==expected["export_sha256"],"LESSON_TRUSTED_EXPORT_SHA_MISMATCH")
    with zipfile.ZipFile(io.BytesIO(data)) as z:
        want={"manifest.json","scenario.json","input_tape.csv","request.json","graph.json","worker.stdout"}|{
            "observed/"+k for k in NATIVE_FILES}
        names=[x.filename for x in z.infolist()]
        need(set(names)==want and len(names)==len(want),"LESSON_EXPORT_MEMBERS")
        files={}
        for entry in z.infolist():
            n=entry.filename;cap=FILE_CAP if n.startswith("observed/") else 128*1024
            need(entry.file_size<=cap and not stat.S_ISLNK(entry.external_attr>>16)
                 and not entry.flag_bits&1 and entry.compress_type in (zipfile.ZIP_DEFLATED,zipfile.ZIP_STORED),
                 "LESSON_EXPORT_FORMAT")
            with z.open(entry) as f:b=f.read(cap+1)
            need(len(b)==entry.file_size,"LESSON_EXPORT_LENGTH");files[n]=b
    mb=files.pop("manifest.json")
    need(sha(mb)==expected["manifest_sha256"] and sha(files["graph.json"])==expected["graph_sha256"],
         "LESSON_TRUSTED_MANIFEST_OR_GRAPH_SHA_MISMATCH")
    m=parse(mb)
    need(m["files"]==describe(files),"LESSON_MEMBER_SHA_MISMATCH")
    req=validate_request(parse(files["request.json"]))
    need(canon(req)==files["request.json"] and req["request_nonce"]==expected["request_nonce"],"LESSON_REQUEST_RECEIPT")
    check,rb,ma,cfg,tape,a,base,old=snapshot(assets,rom,mask)
    need(files["scenario.json"]==cfg and files["input_tape.csv"]==tape
         and files["worker.stdout"]==files["observed/summary.txt"],"LESSON_ORIGINAL_SOURCE_BYTES")
    runs={k:files["observed/"+k] for k in NATIVE_FILES}
    proof,pre=audit_pair(check,base,runs,old,rb,ma,tape)
    g=graph(check,base,a,old,runs,proof,ids)
    need(canon(g)==files["graph.json"],"LESSON_GRAPH_RECONSTRUCTION")
    need(canon(make_manifest(ids,req,m["process"],files,proof,pre))==mb,"LESSON_MANIFEST_RECONSTRUCTION")
    return {"status":"VERIFIED_HOST_F20A_LESSON_ARCHIVE_REOPENED","new_run":False,
            "whole_state_rollback":False,"receipt":expected,"terminal":proof["terminal"],
            "observed":proof["target"]["summary"],"matched_input_after_restore":proof["matched_inputs_after_restore"]}

def cli():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--verify",type=Path,required=True);p.add_argument("--trusted-receipt",type=Path,required=True)
    p.add_argument("--rom",type=Path,required=True);p.add_argument("--mask",type=Path,required=True)
    a=p.parse_args()
    print(canon(verify_bundle(a.verify,parse(sealed(a.trusted_receipt,16384)),a.rom,a.mask)).decode(),end="")
if __name__=="__main__":cli()

