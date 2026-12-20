"""Fresh, bounded, local-only stock B25 worker bridge. No serial or device IO."""
from __future__ import annotations
import argparse
from collections import Counter
import csv
import gzip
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
import zipfile
import full_journal_shared as projection
import native_ui_window_shared as windows
import engine_plan as engine_plans

HERE=Path(__file__).resolve().parent
def need(v,why):
    if not v: raise ValueError(why)
def canonical(v):
    return (json.dumps(v,sort_keys=True,separators=(",",":"),ensure_ascii=True,allow_nan=False)+"\n").encode("ascii")
def sha(b):return hashlib.sha256(b).hexdigest()
def unambiguous(pairs):
    out={}
    for k,v in pairs:
        need(k not in out,"DUPLICATE_JSON_KEY")
        out[k]=v
    return out
def parse(b):
    return json.loads(b.decode("utf-8"),object_pairs_hook=unambiguous,
                      parse_constant=lambda _:need(False,"NONFINITE_NUMBER"))
def block(path,maxlen,expect=None,exact_len=None):
    with path.open("rb") as f:b=f.read(maxlen+1)
    need(len(b)<=maxlen and (exact_len is None or len(b)==exact_len),"BYTE_LIMIT:"+path.name)
    if expect:need(sha(b)==expect,"PIN_MISMATCH:"+path.name)
    return b
def write(path,data):
    with path.open("xb") as f:f.write(data)
def profile_code():
    # Execute only the exact renderer from the previously accepted local backend.
    ns={"__name__":"_existing_pinned_bench_renderer"}
    b=block(HERE/"run405.py",65536,RENDERER_SHA)
    exec(compile(b,"pinned_run405.py","exec"),ns)
    return ns

ROM_SHA="57302f5be00760fae50a1a4e033a19ba7206b0709201f44d5e21f086f4536822"
MASK_SHA="5923ed1baf97bf52dcd9b01f62e9414239412af846ad310ae63c539a473e61b8"
WORKER_SHA="ccdd7761bd94b1a430c5d22aa7ac3ba4156a0273ab73e37d56ba2d9ebcef8416"
RENDERER_SHA="79115fe2045997a4b84b51b675c076e816194e2e08bf215efd8cb2e776488af7"
SOURCE_SHA="1720338d44a22ca6d3a4be1c97b276396f41001020621196c1f6e24d9a955470"
FILE_MAX=4*1024*1024
NATIVE_MAX=32*1024*1024
GZIP_MAX=8*1024*1024
EXPORT_MAX=16*1024*1024
HORIZON_MAX=12_000_000
OVERSHOOT_GUARD=1024 # Reject beyond this envelope; no guarantee all scenarios finish.
SEQ_MAX=100_000
MODE="FRESH_STOCK_B25_VM"
TOKEN_KEYS=("job_id","run_id","launcher_nonce")
EXTRA_PINS=(*TOKEN_KEYS[::2],"source_mode","input_tape_sha256","worker_sha256","observer_source_archive_sha256")
NATIVE_NAMES=("adc_conversions.csv","adc_lifecycle.csv","adc_ram_access.csv","adc_result_reads.csv",
              "bus_outputs.csv","diagnostics.csv","engine_status.csv","exchange.csv","maps.csv","speed.csv","summary.txt","trace.csv")
ROLE_NAMES=tuple(v[0] for v in projection.FILES.values())
BASE_NAMES={"scenario.json","input_tape.csv","source_manifest.json","native_full_export.jsonl.gz","native_full_summary.json"}
EXPORT_NAMES=set(BASE_NAMES)|{"observed/"+x for x in NATIVE_NAMES}
RECEIPT_SCHEMA="motronic405-fresh-receipt.v1"
MANIFEST_SCHEMA="motronic405-fresh-manifest.v1"
REQ_IDS={"job_id":r"job-[a-f0-9]{32}","run_id":r"run-[a-f0-9]{32}","launcher_nonce":r"[a-f0-9]{48}"}
SHA_RE=r"[a-f0-9]{64}"
TRACE="step;cycles;pc_hex;timer2;D2;D4;D5;CB;CD;R8C;4006;44CC;457C;44D0;44DE;4114;4643;R68;B6;B7;C1;C2;baud;watchdog;4472;44CE;44D8;4649;A8;A9;400E;46CE;4526;4528;452A;452C"
RENDERER=None
def render(c):
    if type(c) is dict and c.get("schema")=="motronic405-model-rpm-plan.v1":
        from rpm_aba_plan import rendered
        return rendered(c) # exactly one fully validated predefined RPM/HSI/P23 profile
    if type(c) is dict and c.get('schema')==engine_plans.SCHEMA:
        return engine_plans.rendered(c)
    global RENDERER
    if RENDERER is None:RENDERER=profile_code()
    cfg=RENDERER["validate"](c)
    h=cfg["duration_model_cycles"]
    need(2_000_000<=h<=HORIZON_MAX,"FRESH_HORIZON_2M_TO_12M")
    dat=RENDERER["render"](cfg).encode("ascii")
    need(dat.count(b"\n")<=30000 and len(dat)<1024*1024,"INPUT_TAPE_LIMIT")
    return canonical(cfg),dat,h

def lim():
    resource.setrlimit(resource.RLIMIT_CPU,(12,12))
    resource.setrlimit(resource.RLIMIT_AS,(768*1024*1024,768*1024*1024))
    resource.setrlimit(resource.RLIMIT_CORE,(0,0))
    resource.setrlimit(resource.RLIMIT_FSIZE,(FILE_MAX,FILE_MAX))

def id_check(ids):
    need(type(ids) is dict and set(ids)==set(TOKEN_KEYS) and all(
        type(ids[k]) is str and re.fullmatch(rx,ids[k])
        for k,rx in REQ_IDS.items()),"RUN_IDENTITY")
    return ids

def descriptor(files):
    return {k:{"bytes":len(b),"sha256":sha(b)} for k,b in files.items()}

def dec(s,low,high):
    need(type(s) is str and re.fullmatch(r"0|[1-9][0-9]*|-[1-9][0-9]*",s) and len(s)<=12,"DEC_FORMAT")
    n=int(s)
    need(low<=n<=high,"DEC_RANGE")
    return n

def hexa(s,up=0xffff):
    need(type(s) is str and re.fullmatch(r"0|[1-9a-f][0-9a-f]{0,3}",s),"HEX_FORMAT")
    n=int(s,16)
    need(n<=up,"HEX_RANGE")
    return n

def lines(b):
    need(b.endswith(b"\n") and b"\r" not in b and b"\0" not in b,"ASCII_LF_OUTPUT")
    return b.decode("ascii").splitlines()

def csvrows(b,header):
    rows=lines(b)
    need(rows and rows[0]==header,"CSV_HEADER")
    fields=header.split(";")
    for lineno,line in enumerate(rows[1:],2):
        cells=line.split(";")
        need(len(line)<=4096 and len(cells)==len(fields),"CSV_ROW_FORMAT")
        yield lineno,dict(zip(fields,cells))

def verify_summary(files,tape,h):
    raw=lines(files["observed/summary.txt"])
    need(len(raw)==1,"SUMMARY_LINE_COUNT")
    keys=unambiguous([tuple(k.split("=",1)) for k in raw[0].split()])
    fixed={"status":"complete","resets":"0","watchdog":"0","HSI_lost":"0","HSO_overwrite":"0",
           "overruns":"0","collisions":"0","ROM_check":"PASS","mask":"stock_B25","offline_no_uart_client":"1"}
    extra={"steps","model_cycles","events","final_4472_raw","final_CD_raw","board_frames"}
    need(keys.keys()==set(fixed)|extra and all(keys.get(k)==v for k,v in fixed.items()),"INCOMPLETE_WORKER")
    step=dec(keys["steps"],1,14_000_000)
    actual=dec(keys["model_cycles"],h,h+OVERSHOOT_GUARD)
    consumed,total=(dec(s,1,30000) for s in keys["events"].split("/"))
    need(total==consumed==len(lines(tape)),"INPUT_TAPE_COUNTER")
    prev=None;count=0
    for line,row in csvrows(files["observed/trace.csv"],TRACE):
        t=dec(row["cycles"],0,actual)
        ins=dec(row["step"],0,step); hexa(row["pc_hex"])
        for k,v in row.items():
            if k not in ("cycles","step","pc_hex"):dec(v,0,65535)
        need((prev is None and (t,ins)==(0,0)) or
             (prev is not None and (t>prev[0] and ins>prev[1])),"TRACE_TIME_OR_STEP_ORDER")
        prev=(t,ins);count+=1
    need(prev==(actual,step) and count>=2,"TERMINAL_TRACE_MISMATCH")
    need(row["watchdog"]=="0" and (row["4472"],row["CD"])==
         (keys["final_4472_raw"],keys["final_CD_raw"]),"TERMINAL_TRACE_FIELDS")
    return {"requested_horizon":h,"terminal_tick":actual,"overshoot_ticks":actual-h,
            "steps":step,"input_tape_rows":total,"input_events_consumed":consumed,
            "trace_rows":count,"board_frames_reported":dec(keys["board_frames"],0,10000)}

def audit_native(files,tape,terminal):
    hi=terminal["terminal_tick"]
    parsed={}
    expected=[(int(t),int(a),int(v)) for t,k,a,v in (l.split(";") for l in lines(tape)) if k=="ADC"]
    for p in ROLE_NAMES:
        local_seq=0
        kinds=next(ks for name,ks in projection.FILES.values() if name==p)
        for line,r in csvrows(files[p],";".join(projection.FIELDS)):
            s=dec(r["seq"],1,SEQ_MAX)
            t=dec(r["cycle"],0,hi)
            pc=hexa(r["pc"]); k=r["kind"]; a=hexa(r["address_hex"])
            v=dec(r["value"],0,65535);aux=dec(r["aux"],-1,HORIZON_MAX)
            need(k in kinds and s>local_seq and s not in parsed,"NATIVE_ROLE_OR_SEQUENCE")
            local_seq=s
            parsed[s]=(t,pc,k,a,v,aux)
    n=len(parsed)
    need(0<n<=SEQ_MAX and set(parsed)==set(range(1,n+1)),"NATIVE_SEQUENCE_COVERAGE")
    counts=Counter();clock=-1;result=None;pending=None;busy=False
    sampled=[];actual=[];complete_lag=Counter()
    analog={};ram={};prior=unknown=0;high_reads=0;early_reads=0
    transition=[];waiting_adc0=None
    for s in range(1,n+1):
        t,pc,k,a,v,aux=parsed[s]
        need(clock<=t,"OBSERVER_CLOCK_REGRESSION")
        clock=t;counts[k]+=1
        if k=="Z":
            need(s==1 and t==0 and pc==0x2080 and a==2 and aux==0 and v==0x7ff0,"RESET_MARKER")
            result=v
        elif k=="A":
            need(a<8 and v<=1023 and 0<=t-aux<=OVERSHOOT_GUARD,"APPLY_RAW_OR_TIME")
            actual.append((aux,a,v));analog[a]=v
            if a==0:
                waiting_adc0={"target_tick":aux,"apply_tick":t,"apply_seq":s,"raw10":v,"sampled":False}
                transition.append(waiting_adc0)
        elif k=="S":
            need(a<=255 and -1<=aux<=7 and pending is None and a&7 in analog and v==analog[a&7],"ADC_SAMPLE_STATE")
            pending=(t,a,v);busy=False;sampled.append((t,pc,a,aux,v))
            if a&7==0 and waiting_adc0 and not waiting_adc0["sampled"]:
                waiting_adc0.update(sampled=True,sample_seq=s,sample_tick=t)
        elif k=="B":
            need(a==2 and aux==0 and result is not None and pending is not None and not busy and
                 t-pending[0]==16 and v==result|8,"ADC_BUSY_STATE")
            busy=True;result=v
        elif k=="C":
            need(a==2 and aux==0 and pending is not None and busy and v==((pending[2]<<6)|(pending[1]&7))
                 and t-pending[0] in (182,316),"ADC_COMPLETE_STATE")
            complete_lag[t-pending[0]]+=1
            result=v;pending=None;busy=False
        elif k=="R":
            need(a in (2,3) and 0<=aux<=14 and result is not None and v==(result>>(8*(a-2)))&255,"ADC_REGISTER_READ_STATE")
            if pc==0xdabb:
                need(a==3 and pending is None and result&7==0,"ADC0_COMPLETED_HIGH_READ");high_reads+=1
            if pc==0xda8d:
                need(a==2 and pending is not None and pending[1]&7==0,"ADC0_EARLY_READ");early_reads+=1
        else:
            need(a in (0x8c,0x8d,0x457c,0x457d) and v<=255 and aux==0,"RAM_BYTE_ROLE")
            if k=="w":ram[a]=v
            elif a in ram:need(v==ram[a],"RAM_PRIOR_WRITE_MISMATCH");prior+=1
            else:unknown+=1
    samples=[(dec(r["cycle"],0,hi),hexa(r["pc"]),dec(r["command"],0,255),
              dec(r["selector"],-1,7),dec(r["raw10"],0,1023)) for _,r in
             csvrows(files["observed/adc_conversions.csv"],"cycle;pc;command;selector;raw10")]
    need(samples and sampled==samples,"NATIVE_SAMPLE_CROSS_STREAM")
    need(actual==expected,"APPLIED_ADC_TAPE_MISMATCH")
    need(counts["Z"]==1 and counts["S"]==counts["C"]+int(pending is not None),"ADC_CONSERVATION")
    need(early_reads==high_reads or (pending and early_reads==high_reads+1 and pending[1]&7==0),
         "ADC0_READ_CONSERVATION")
    terminal.update(observer_events=n,adc_apply_events=len(actual),adc_samples=len(samples),adc_pending=int(pending is not None))
    return {"counts":dict(counts),"adc0_step_receipts":transition,"ram_reads_matched":prior,
            "ram_reads_before_first_observed_write":unknown,"adc0_high_reads":high_reads,
            "adc0_early_reads":early_reads,"completion_latency_model_ticks":{str(k):v for k,v in complete_lag.items()}}

def metadata(inputs,ids):
    source=canonical({"schema":"motronic405-native-members.v1",**ids,
                      "files":descriptor({k:b for k,b in inputs.items() if k.startswith("observed/")})})
    ident={**ids,"source_mode":MODE,"rom_sha256":ROM_SHA,"mask_sha256":MASK_SHA,
         "worker_sha256":WORKER_SHA,"observer_source_archive_sha256":SOURCE_SHA,
         "source_archive_sha256":None,"observer_archive_sha256":None,
         "scenario_sha256":sha(inputs["scenario.json"]),"scenario_sha_status":"CANONICAL_BENCH_CONFIG",
         "input_tape_sha256":sha(inputs["input_tape.csv"]),"source_manifest_sha256":sha(source),
         "schema_version":"motronic_studio_adc03_fresh.v1","time_basis":"MODEL_CYCLES","causal_basis":"UNKNOWN"}
    return source,ident

def source_check(files):
    config=parse(files["scenario.json"])
    cfg,tape,h=render(config)
    need(cfg==files["scenario.json"] and tape==files["input_tape.csv"],"SCENARIO_OR_TAPE_BYTES")
    need(sum(len(b) for k,b in files.items() if k.startswith("observed/"))<=NATIVE_MAX,"NATIVE_TOTAL_LIMIT")
    terminal=verify_summary(files,tape,h)
    proof=audit_native(files,tape,terminal)
    return config,terminal,proof

def analyze(files,ids,journal_out=None,*,rom=None):
    id_check(ids)
    config,terminal,native=source_check(files)
    projection_name=engine_plans.MEMBER
    if config.get("schema")==engine_plans.SCHEMA:
        from engine_profile import qualify
        proof,body=qualify(files,config,terminal,ids,rom)
        if projection_name in files:need(files[projection_name]==body,"ENGINE_PROJECTION_RECONSTRUCTION")
        else:files[projection_name]=body
        native["combined_engine"]=proof
    else:need(projection_name not in files,"ENGINE_PROJECTION_ON_OTHER_PROFILE")
    source,ident=metadata(files,ids)
    raw,_counts,pairs,adjacent=projection.project_raw(
        {k:files[k] for k in ROLE_NAMES},ident,terminal["observer_events"],native["counts"])
    base={**ident,"events":terminal["observer_events"],"counts":native["counts"],
        "same_pc_cycle_pairs":pairs,"adjacent_only_pairs":adjacent,
        "atomicity":"UNKNOWN","clock":"MODEL_CYCLES","source_storage":"RAW_BYTES_NOT_PHYSICAL"}
    summary=projection.emit(raw,base,journal_out)
    return source,ident,terminal,native,summary,raw

def manifest(files,ident,terminal,proof):
    return {"schema":MANIFEST_SCHEMA,**ident,
            "terminal":terminal,"native_observations":proof,
            "physical_measurement":False,"transport":"NONE",
            "files":descriptor(files)}

def zip_out(path,files,manifest_bytes):
    with zipfile.ZipFile(path,"x",compression=zipfile.ZIP_DEFLATED,compresslevel=6) as zipf:
        for name,data in sorted({**files,"manifest.json":manifest_bytes}.items()):
            info=zipfile.ZipInfo(name,(1980,1,1,0,0,0))
            info.external_attr=0o100600<<16
            zipf.writestr(info,data,
                 compress_type=zipfile.ZIP_STORED if name.endswith(".gz") else zipfile.ZIP_DEFLATED,
                 compresslevel=6)

def receipt(ids,manifest_bytes,export_bytes):
    return {"schema":RECEIPT_SCHEMA,**ids,"manifest_sha256":sha(manifest_bytes),"export_sha256":sha(export_bytes)}

def receipt_check(expected):
    need(type(expected) is dict and set(expected)=={"schema",*TOKEN_KEYS,"manifest_sha256","export_sha256"}
         and expected.get("schema")==RECEIPT_SCHEMA,"TRUSTED_LAUNCHER_RECEIPT_REQUIRED")
    id_check({k:expected[k] for k in TOKEN_KEYS})
    need(all(type(expected[k]) is str and re.fullmatch(SHA_RE,expected[k])
             for k in ("manifest_sha256","export_sha256")),"INVALID_TRUSTED_SHA_FORMAT")

def read_bundle(path,expected):
    receipt_check(expected)
    b=block(Path(path),EXPORT_MAX)
    need(sha(b)==expected["export_sha256"],"TRUSTED_EXPORT_SHA_MISMATCH")
    with zipfile.ZipFile(io.BytesIO(b)) as z:
        names=[s.filename for s in z.infolist()]
        standard=EXPORT_NAMES|{"manifest.json"}
        need(len(names)==len(set(names)) and set(names) in (standard, standard|{engine_plans.MEMBER}),"ZIP_ROLE_SET")
        payload={}
        for entry in z.infolist():
            cap=GZIP_MAX if entry.filename.endswith(".gz") else FILE_MAX
            need(entry.file_size<=cap and not entry.flag_bits&1 and
                 entry.compress_type in (zipfile.ZIP_STORED,zipfile.ZIP_DEFLATED) and
                 not stat.S_ISLNK(entry.external_attr >> 16),"ZIP_FILE_LIMIT_OR_TYPE")
            with z.open(entry) as f:payload[entry.filename]=f.read(cap+1)
            need(len(payload[entry.filename])==entry.file_size,"ZIP_FILE_LENGTH")
    mb=payload.pop("manifest.json")
    need(sha(mb)==expected["manifest_sha256"],"TRUSTED_MANIFEST_SHA_MISMATCH")
    m=parse(mb); fmt=descriptor(payload)
    need(m.get("files")==fmt,"CAPTURE_MEMBER_HASH_MISMATCH")
    return payload,m

def verify_bundle(path,trusted_receipt,*,rom=None):
    """Verify exported artifacts against an independently obtained receipt.
    Treat every imported ZIP as an archive, not as fresh execution.
    """
    files,m=read_bundle(path,trusted_receipt)
    ids={k:trusted_receipt[k] for k in TOKEN_KEYS}
    working={k:b for k,b in files.items() if k.startswith("observed/") or
             k in ("scenario.json","input_tape.csv",engine_plans.MEMBER)}
    src,ident,terminal,proof,summary,_=analyze(working,ids,rom=rom)
    need((engine_plans.MEMBER in files)==("combined_engine" in proof),"ENGINE_EXPORT_PROJECTION_ROLE")
    need(src==files["source_manifest.json"],"SOURCE_MANIFEST_REPLAY")
    gz=files["native_full_export.jsonl.gz"]
    expected_s={**summary,"gzip_sha256":sha(gz)}
    need(canonical(expected_s)==files["native_full_summary.json"],"JOURNAL_SUMMARY_MISMATCH")
    # Exact normalized JSONL reconstructed from the actual CSV bytes, not the
    # supplied JSONL metadata or an import-provided run id.
    h=hashlib.sha256();rows=0;total=0
    with gzip.GzipFile(fileobj=io.BytesIO(gz),mode="rb") as f:
        while line:=f.readline(4097):
            need(len(line)<=4096 and line.endswith(b"\n"),"JOURNAL_LINE_LIMIT")
            rows+=1;total+=len(line)
            need(rows<=terminal["observer_events"] and total<=128*1024*1024,"JOURNAL_BOUNDS")
            h.update(line)
    need(rows==terminal["observer_events"] and h.hexdigest()==summary["jsonl_sha256"],"JOURNAL_RECONSTRUCTION_SHA_MISMATCH")
    need(m==manifest(files,ident,terminal,proof),"MANIFEST_RECONSTRUCTION")
    return {"status":"VERIFIED_HOST_ARCHIVE_REOPENED","fresh_run":False,
            "receipt":trusted_receipt,"terminal":terminal,"verification":"exact native CSV reconstruction and independent launcher digest",
            **({"engine":proof["combined_engine"]} if "combined_engine" in proof else {})}

class Capture:
    def __init__(self,job,ids,ms,summary,raw,proof):
        self.job=job
        self.ids=ids
        self.receipt=ms
        self.summary=summary
        self.raw=raw
        self.proof=proof
        self.root=Path(job.name)
    def check(self,ids):
        id_check(ids)
        need(ids==self.ids,"STALE_OR_FOREIGN_RUN")
    def window(self,start,end,series,limit):
        if series==engine_plans.SERIES:
            stored=getattr(self,"engine_projection",None)
            need(stored is not None,"ENGINE_PROJECTION_NOT_QUALIFIED")
            need(type(start) is int and start==0 and type(end) is int and end==self.proof["terminal_tick"] and
                 type(limit) is int and limit==2000,"ENGINE_PROJECTION_EXACT_BOUNDARY")
            return {**self.receipt,"projection_sha256":sha(stored),"projection_canonical":stored.decode("ascii")}
        need(type(start) is int and type(end) is int and 0<=start<=end<=self.proof["terminal_tick"]
             and type(series) is str and series in windows.SERIES,"WINDOW_DOMAIN")
        # summary was sealed in this launcher before publication, never browser-provided.
        result=windows._window_trusted(self.root/"native_full_export.jsonl.gz",self.summary,start,end,[series],limit,EXTRA_PINS)
        return {**self.receipt,"result":result}
    def event(self,seq):
        need(type(seq) is int and 1<=seq<=len(self.raw),"EVENT_SEQ_RANGE")
        r=self.raw[seq]
        p=self.raw[r["partner_seq"]] if r.get("partner_seq") else None
        return {**self.receipt,"event":r,"partner":p,"line":canonical(r).decode("ascii").rstrip("\n"),
                "partnerLine":canonical(p).decode("ascii").rstrip("\n") if p else None}
    def export(self):
        p=self.root/"capture.zip"
        return block(p,EXPORT_MAX,self.receipt["export_sha256"])

class FreshBridge:
    """Call only on the existing synchronous localhost handler. Exactly one active job."""
    def __init__(self,private,worker,rom,mask):
        need(platform.system()=="Linux" and platform.machine()=="x86_64","QUALIFIED_LINUX_AMD64_ONLY")
        self.private=Path(private)
        need(self.private.is_dir(),"NO_PRIVATE_ROOT")
        data=block(Path(worker),FILE_MAX,WORKER_SHA)
        rb=block(Path(rom),32768,ROM_SHA,32768)
        mb=block(Path(mask),8192,MASK_SHA,8192)
        self.worker=self.private/"adc03-observer"
        self.rom=self.private/"adc03-rom"
        self.mask=self.private/"adc03-mask"
        for p,b,mode in ((self.worker,data,0o500),(self.rom,rb,0o400),(self.mask,mb,0o400)):
            write(p,b);p.chmod(mode)
        self.current=None
        self.engine_nonces=set()
    def close(self):
        x=self.current;self.current=None
        if x:x.job.cleanup()
    def preflight_engine(self,config):
        prepared=render(config)
        nonce=config["request_nonce"]
        need(nonce not in self.engine_nonces,"ENGINE_REQUEST_NONCE_ALREADY_USED")
        need(len(self.engine_nonces)<256,"ENGINE_REQUEST_NONCE_LIMIT_RESTART_LOCAL_LAUNCHER")
        return prepared
    def run(self,config):
        if type(config) is dict and config.get("schema")==engine_plans.SCHEMA:
            cfg,tape,h=self.preflight_engine(config)
            self.close()
            self.engine_nonces.add(config["request_nonce"])
        else:
            self.close() # preserve legacy stock behavior
            cfg,tape,h=render(config)
        job=tempfile.TemporaryDirectory(dir=self.private,prefix="m405-fresh-")
        root=Path(job.name)
        ids={"job_id":"job-"+secrets.token_hex(16),"run_id":"run-"+secrets.token_hex(16),
             "launcher_nonce":secrets.token_hex(24)}
        try:
            for path,cap,pin in ((self.worker,FILE_MAX,WORKER_SHA),(self.rom,32768,ROM_SHA),(self.mask,8192,MASK_SHA)):
                block(path,cap,pin)
            output=root/"observed";output.mkdir(mode=0o700)
            write(root/"scenario.json",cfg);write(root/"input_tape.csv",tape)
            (root/"input_tape.csv").chmod(0o400)
            with (root/"worker.stdout").open("xb") as log:
                p=subprocess.run([str(self.worker.resolve()),str(self.rom.resolve()),str(self.mask.resolve()),
                   str(root.resolve()/"input_tape.csv"),str(output.resolve()),str(h)],
                   cwd=root,stdin=subprocess.DEVNULL,stdout=log,stderr=subprocess.STDOUT,close_fds=True,
                   timeout=16,check=False,env={"LC_ALL":"C","LANG":"C"},preexec_fn=lim,start_new_session=True)
            need(p.returncode==0,"WORKER_EXIT_NONZERO")
            for path,cap,pin in ((self.worker,FILE_MAX,WORKER_SHA),(self.rom,32768,ROM_SHA),(self.mask,8192,MASK_SHA)):
                block(path,cap,pin)
            need(block(root/"input_tape.csv",1024*1024)==tape and block(root/"scenario.json",16384)==cfg,
                 "MUTATED_SCENARIO_OR_INPUT_TAPE")
            need({x.name for x in output.iterdir()}==set(NATIVE_NAMES) and
                 all(stat.S_ISREG(p.lstat().st_mode) for p in output.iterdir()),"NATIVE_WORKER_MEMBER_SET")
            files={"observed/"+n:block(output/n,FILE_MAX) for n in NATIVE_NAMES}
            need(block(root/"worker.stdout",8192)==files["observed/summary.txt"],"NATIVE_STDOUT_SUMMARY_MISMATCH")
            files.update({"scenario.json":cfg,"input_tape.csv":tape})
            gz=root/"native_full_export.jsonl.gz"
            src,ident,terminal,proof,summary,raw=analyze(files,ids,gz,rom=self.rom)
            journal=block(gz,GZIP_MAX);summary["gzip_sha256"]=sha(journal)
            files.update({"native_full_export.jsonl.gz":journal,"native_full_summary.json":canonical(summary),"source_manifest.json":src})
            m=manifest(files,ident,terminal,proof);mb=canonical(m)
            capture=root/"capture.zip";zip_out(capture,files,mb)
            rec=receipt(ids,mb,block(capture,EXPORT_MAX))
            # Compare decompressed bytes, not gzip size or a caller-provided internal hash.
            hs=hashlib.sha256();size=0;cnt=0
            with gzip.open(gz,"rb") as f:
                for line in f:
                    size+=len(line);cnt+=1
                    need(size<=128*1024*1024 and len(line)<=4096 and cnt<=terminal["observer_events"],"JOURNAL_SEAL_BOUNDS")
                    hs.update(line)
            need(cnt==terminal["observer_events"] and hs.hexdigest()==summary["jsonl_sha256"],"JOURNAL_SEAL_RECONSTRUCTION")
            self.current=Capture(job,ids,rec,summary,raw,terminal)
            if engine_plans.MEMBER in files:
                self.current.engine_projection=files[engine_plans.MEMBER]
            return {**rec,"mode":MODE,"manifest":m,"manifest_canonical":mb.decode("ascii")}
        except BaseException:
            job.cleanup();raise
    def request(self,endpoint,p):
        if endpoint=="run":
            return self.run(p)
        c=self.current
        need(c is not None,"NO_ACTIVE_RUN")
        extra={"window":{"start","end","series","limit"},"event":{"seq"},"export":set()}[endpoint]
        need(type(p) is dict and set(p)==set(TOKEN_KEYS)|extra,"QUERY_FIELDS")
        c.check({k:p[k] for k in TOKEN_KEYS})
        if endpoint=="window":
            return c.window(p["start"],p["end"],p["series"],p["limit"])
        if endpoint=="event":
            return c.event(p["seq"])
        return c.export()

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--verify",type=Path,required=True)
    p.add_argument("--trusted-receipt",type=Path,required=True)
    a=p.parse_args()
    print(canonical(verify_bundle(a.verify,parse(block(a.trusted_receipt,16384)))).decode(),end="")

if __name__=="__main__":
    main()

