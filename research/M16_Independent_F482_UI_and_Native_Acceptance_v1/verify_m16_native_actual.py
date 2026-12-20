#!/usr/bin/env python3
"""Independent M16 F482 actual-capture and native graph audit; imports no model or live transport."""
import argparse,copy,importlib,io,json,re,stat,sys,zipfile
from datetime import datetime
from pathlib import Path
from unittest.mock import patch

from verify_f482_pair import load,manifest,evaluate,binding,desc,clear_json as parse,REC,ZIP,WORKER,ROM,MASK,TAPE,NEW_ROLES
from f482_oracle import predict,rows,H,need,TICK,POST
from native_adc_same_run import tape_rows
from verify_m16_f482_preflight import MODULE,EXPECTED

PROFILE=EXPECTED["profile"]
RECIPE=EXPECTED["recipe_id"]
MODE="FRESH_F482_VM_LESSON"
OLD="ARCHIVED_F482_QUALIFICATION_CONTROL"
RECEIPT_SCHEMA="motronic405-f482-lesson-receipt.v1"
MANIFEST_SCHEMA="motronic405-f482-lesson-manifest.v1"
GRAPH_SCHEMA="motronic405-f482-lesson-graph.v1"
NORM_SHA="4726d76e11dcde8525eb6dc52cbd645a9055f02ec92ccb3f4d9edfccf08294df"
NORM_ID={"job_id":"f482job-"+"0"*32,"run_id":"f482lessonrun-"+"1"*32,"launcher_nonce":"2"*48}
IDS=tuple(NORM_ID)
QUAL_WITNESS="58130cc5bc7ec06f77a8fcd77de7b71574947a370052137cf0b74211095b7c21"
QUAL_RAW_LIB="libfile_fde3_f-e1b6d5360c00819190cb38573383e5e8_95bc02ee52f081919164aa33f980b9a6"
SCENARIO_SHA="5fbc04124e13aca491ac1d28de18c26f1c67e0d9bb9979fa60495aee56872b92"
SERIES=("cell","q8","r20","publishedAD","consumedAD")
META={"manifest.json","scenario.json","input_tape.csv","request.json","graph.json","worker.stdout"}
ROLES=META|{"observed/"+n for n in NEW_ROLES}
LIMITS={"manifest.json":128*1024,"scenario.json":8192,"request.json":4096,"graph.json":256*1024,"worker.stdout":8192}
HEX32=r"[0-9a-f]{32}"
SHA=r"[0-9a-f]{64}"
def can(x):
    return (json.dumps(x,ensure_ascii=True,sort_keys=True,separators=(",",":"),allow_nan=False)+"\n").encode("ascii")
def sub(q,keys):return {k:q[k] for k in keys}
def read_receipt(r):
    need(set(r)=={"schema","recipe_id","profile","mode",*IDS,"request_nonce","manifest_sha256","graph_sha256","export_sha256"} and
         (r["schema"],r["recipe_id"],r["profile"],r["mode"])==(RECEIPT_SCHEMA,RECIPE,PROFILE,MODE) and
         all(re.fullmatch(p,r[k]) for k,p in (
             ("job_id","f482job-"+HEX32),("run_id","f482lessonrun-"+HEX32),
             ("launcher_nonce",r"[0-9a-f]{48}"),("request_nonce",HEX32),
             ("manifest_sha256",SHA),("graph_sha256",SHA),("export_sha256",SHA))),"exact detached F482 recipe receipt")
def bind(raw,r):
    read_receipt(r);need(H(raw)==r["export_sha256"],"trusted detached export SHA cannot be replaced by rehashing")
    with zipfile.ZipFile(io.BytesIO(raw)) as z:
        l=z.infolist()
        need(len(l)==len({i.filename for i in l})==15 and {i.filename for i in l}==ROLES and
             sum(i.file_size for i in l)<=8*1024*1024 and all(
             0<i.file_size<=LIMITS.get(i.filename,3*1024*1024) and not stat.S_ISLNK(i.external_attr>>16) and
             i.compress_type in (zipfile.ZIP_STORED,zipfile.ZIP_DEFLATED) and not i.flag_bits&1 for i in l) and
             z.testzip() is None,"exact 15 capture roles, no archived A/B, duplicate or ROM payload")
        f={n:z.read(n) for n in ROLES}
    need(H(f["manifest.json"])==r["manifest_sha256"] and H(f["graph.json"])==r["graph_sha256"],"trusted external manifest/graph SHA")
    m=parse(f["manifest.json"]);g=parse(f["graph.json"]);q=parse(f["request.json"])
    need(m["files"]=={n:desc(f[n]) for n in f if n!="manifest.json"} and
         all(can(x)==f[n] for x,n in ((m,"manifest.json"),(g,"graph.json"),(q,"request.json"))),
         "frozen manifest expands exact member hashes and canonical output")
    expect={**EXPECTED,"request_nonce":r["request_nonce"]}
    need(q==expect and all(type(q[k]) is type(v) for k,v in expect.items()) and
         m["request"]==q and m["request_sha256"]==H(f["request.json"]) and
         m["schema"]==MANIFEST_SCHEMA and sub(m,IDS)==sub(r,IDS) and sub(g,IDS)==sub(r,IDS) and
         H(f["scenario.json"])==SCENARIO_SHA and H(f["input_tape.csv"])==TAPE and len(f["input_tape.csv"])==73195,
         "actual one permitted recipe/request nonce/profile, exact scenario and fixed measured model input tape")
    return f,m,g

def stored_source(qual,fw,mask):
    z,si=manifest(load(qual,ZIP),30)
    with z:
        r=z.read("pair_receipt.json");need(H(r)==REC,"existing archival qualification receipt")
        q=parse(r);refs=q["runs"]
        a,b=[{n:z.read(k+"/native/"+n) for n in NEW_ROLES} for k in ("A","B")]
        for data,j in zip((a,b),refs):binding(data,j["native"])
        t=z.read("input_tape.csv");need(H(t)==TAPE and len(tape_rows(t,7200003))==4613,"exact M14 fixed prefix")
    return q,refs,a,b,t

def expected_points(data,proof,case):
    """Independent selectors: rows from real witnesses, then reconstruct the presented words/bytes."""
    ns=rows(data["native_access.csv"])
    nt=rows(data["native_steps.csv"])
    a=case=="A"
    sr=lambda seq:ns[seq-1]
    st={int(x["step"]):x for x in nt}
    start=66 if a else 67
    def byte(role,row,addr,pc,raw,c,d2,member="native_access.csv"):
        need((row["cpu_addr"],row["pc"],int(row["value_raw"]))==(addr,pc,raw),"underlying exact source bytes")
        return (role,member,[row],raw,c,d2)
    def word(role,step,pc,addr,raw,c,d2):
        mem=[x for x in ns if int(x["step"])==step and x["phase"]=="OP" and x["kind"]=="W" and
             int(x["cpu_addr"],16) in (addr,addr+1) and x["pc"]==pc]
        need([int(x["cpu_addr"],16) for x in mem]==[addr,addr+1] and
             int(mem[0]["value_raw"])|(int(mem[1]["value_raw"])<<8)==raw and
             st[step]["exec_pc"]==pc and st[step]["tick_fetch"]==mem[0]["tick"],"native little-endian exact ordered two-byte word")
        return (role,"native_access.csv",mem,raw,c,d2)
    cell=[byte("NATIVE_F482_TARGET_READ",sr(449),"f482","36f0",start,1,30)]
    cell += [byte("LATER_NATIVE_STOCK_F482_REREAD",sr(seq),"f482",pc,66,2,38) for seq,pc in ((2210,"3703"),(2233,"3722"))]
    q8=[word("NATIVE_36A2_R48_Q8_8",414827,"36a2",0x48,proof["native_first_view"]["R48"],1,30),
        word("NATIVE_36A2_R48_Q8_8",533608,"36a2",0x48,17314,2,38)]
    r20=[word("A3E6_AFTER_F425_SUBTRACTION",414831,"a3e6",0x20,32835 if a else 32834,1,30),
         word("A3E6_AFTER_SEPARATE_F337",414912,"a3e6",0x20,32829 if a else 32828,1,30),
         word("BD3D_FIRST_OVERWRITE_AFTER_AD_PUBLICATION",415148,"bd3d",0x20,3480,1,30),
         word("LATER_A3E6_STOCK_F425",533612,"a3e6",0x20,32835,2,38),
         word("LATER_A3E6_STOCK_F337",533786,"a3e6",0x20,32829,2,38)]
    ap=61 if a else 60
    pub=[byte("A386_PUBLISHED_AD",sr(814),"ad","a386",ap,1,30),
         byte("A386_PUBLISHED_AD",sr(2804),"ad","a386",61,2,38)]
    rr=proof["AD_consumer_after_scope"]["native_reads"][0]
    read=[byte("E597_CONSUMED_AD_NO_OBSERVED_BRANCH_CHANGE",rr,"ad","e597",ap,1,30,"ad_chain.csv")]
    return dict(zip(SERIES,(cell,q8,r20,pub,read)))

def check_projection(g,r,srcA,srcB,prA,prB,refs,normalized=True):
    need(g["schema"]==GRAPH_SCHEMA and g["profile"]==PROFILE and g["recipe_id"]==RECIPE and
         sub(g,IDS)==sub(r,IDS) and g["time_basis"]=="MODEL_CYCLES" and
         g["plot_policy"]=="SEPARATE_RUN_LANES_NO_CROSS_JOIN" and g["series_keys"]==list(SERIES) and
         g["physical_measurement"] is False and g["physical_units"]=="UNKNOWN" and
         g["whole_state_rollback"] is False and g["guest_rom_changed"] is False and
         g["same_cell_later_stock_reread_observed"] is True and g["observed_E597_AF_PSW_or_branch_change"] is False,
         "model-only lane split and no false complete rollback, units or branch claim")
    lanes=g["lanes"]
    need(len(lanes)==2 and [(x["role"],x["lane_id"],x["fresh_run"]) for x in lanes]==
         [(OLD,refs[0]["run_id"],False),(MODE,r["run_id"],True)] and
         r["run_id"] not in {j["run_id"] for j in refs},"archived A and novel launched B namespaces are genuinely separate")
    need(lanes[0]["qualification_raw_capture_sha256"]==ZIP and lanes[0]["qualification_zip_sha256"]==QUAL_WITNESS and
         lanes[0]["qualification_receipt_sha256"]==REC and lanes[0]["qualification_library_id"]==QUAL_RAW_LIB,
         "raw qualification ZIP and verification ZIP are distinct exact sources")
    audit={}
    for name,ln,ds,pr,prefix in (("A",lanes[0],srcA,prA,"A/native/"),("B",lanes[1],srcB,prB,"observed/")):
        old=name=="A";view=expected_points(ds,pr,name);S={
            member:(H(b),rows(b)) for member,b in ds.items() if member.endswith(".csv")}
        def src(member,rr):
            j=int(rr["seq"])
            h,allrows=S[member]
            need(allrows[j-1]==rr,"source row number points to true selected native operand")
            return {"source_member":prefix+member,"source_line":j+1,"source_sha256":h,"native_row":rr}
        def item(x,member,rr):
            need(sub(x,("source_member","source_line","source_sha256","native_row"))==src(member,rr) and
                 (x["pc"],x["cycle"],x["units"],x["source_role"])==(rr["pc"].upper(),int(rr["tick"]),"RAW",ln["role"]),
                 "a graph point must reopen exact native CSV row, lane, PC, tick and source hash")
        need(ln["record_count"]==3322 and ln["next_record_count"]==1876 and ln["terminal_tick"]==7200020 and
             set(ln["series"])==set(SERIES),"actual graph dimensions")
        for axis,desc0 in view.items():
            v=ln["series"][axis]
            need(len(v)==len(desc0),"exact graph point count and no graph truncation")
            for p,(role,member,rs,raw,c,d2) in zip(v,desc0):
                item(p,member,rs[0])
                need((p["role"],p["raw"],p["call_id"],p["axis_d2"])==(role,raw,c,d2),"graph exact operand/result and natural context")
                if len(rs)==2:
                    bef=sum(int(j["old_raw"])<<(8*i) for i,j in enumerate(rs))
                    need(p["native_byte_sources"]==[src(member,x) for x in rs] and p["previous_raw"]==bef and
                         p["multi_byte_atomicity"]=="NOT_CLAIMED","two byte sources per word, no asserted atomic write")
                if axis=="cell":
                    need(p["stock_raw"]==66 and p["effective_raw"]==raw and p["view_read_source"]==
                          (src("view_reads.csv",S["view_reads.csv"][1][0]) if not old and c==1 else None),
                          "only qualified target has a substituted data read")
                if axis=="publishedAD":
                    need(p["previous_raw"]==int(rs[0]["old_raw"]),"ADI publication old RAW not inferred rollback")
                if axis=="consumedAD":
                    need(p["af_reference_raw"]==66 and p["branch_effect_observed"] is False,"E597 observation does not assert branch change")
        edges=S["view_events.csv"][1]
        need(len(edges)==len(ln["markers"])==(0 if old else 2),"view markers exist solely in actually treated B")
        for i,(point,ev) in enumerate(zip(ln["markers"],edges)):
            item(point,"view_events.csv",ev)
            q=("APPLY",TICK,66,67) if i==0 else ("RESTORE",POST,67,66)
            need((point["role"],point["cycle"],point["before_raw"],point["after_raw"])==q and
                 point["raw"]==q[3] and point["call_id"]==1 and point["axis_d2"]==30 and
                 point["guest_rom_differences"]==point["guest_mask_differences"]==0 and
                 point["effective_view_differences"]==1-i,"exact restore of one private read view before downstream effects")
        audit[name]={"lane":ln["lane_id"],"rows_per_role":{a:len(x) for a,x in ln["series"].items()},
          "native_values_per_role":{a:[x["raw"] for x in v] for a,v in ln["series"].items()},"native_markers_seconds_not_claimed":[x["cycle"] for x in ln["markers"]]}
    if normalized:
        z=copy.deepcopy(g);z.update(NORM_ID);z["lanes"][1]["lane_id"]=NORM_ID["run_id"]
        need(H(can(z))==NORM_SHA,"only normalized transient IDs may differ: every non-ID native feature matches frozen graph contract")
    return audit

def verify_manifest(m,r,f,refs,a):
    need(m["profile"]==PROFILE and m["recipe_id"]==RECIPE and m["mode"]==MODE and
         m["fresh_run"] is True and m["worker_executions"]==1 and m["control_origin"]==OLD and
         m["transport"]=="NONE" and m["treatment_kind"]=="ONE_FIXED_PRIVATE_DATA_READ_VIEW" and
         m["physical_units"]=="UNKNOWN" and m["scope"]=="ONE_FIXED_PRIVATE_DATA_READ_VIEW; NO_ECU; NEVER_EXPORT_ROM" and
         all(m[k] is False for k in ("physical_measurement","guest_rom_changed","guest_mask_changed","export_contains_rom",
                                  "whole_state_rollback","allowed_device_write","catalog_editable")) and
         m["original_files_verified_unchanged_after"] is True and m["source_qualification_matched_by_hash_only"] is True and
         m["file_roles"]=={"archived_control_exported":False,"fresh_native_prefix":"observed/"},
         "exact source identity, virtual treatment only; no committed writes, no old A in new ZIP")
    t=m["terminal"];p=m["process"]
    need(type(p["pid"]) is int and p["pid"]>0 and p["exit"]==0 and 0<p["elapsed_monotonic_ns"]<=18*10**9 and
         datetime.fromisoformat(p["start_utc"])<datetime.fromisoformat(p["end_utc"]) and
         p["stdout_sha256"]==H(f["worker.stdout"]) and f["worker.stdout"]==f["observed/summary.txt"],
         "actual bounded supervisor process ledger and native stdout pin")
    p0={k:v for k,v in [s.split("=",1) for s in f["observed/summary.txt"].decode("ascii").split()]}
    need((t["requested_model_tick"],t["model_tick"],t["instruction_steps"],t["input_tape_events_consumed"],t["overshoot"])==
         (7200003,7200020,539079,4613,17) and
         (p0["terminal_tick"],p0["steps"],p0["applied"],p0["status"])==("7200020","539079","4613/4613","complete") and
         t["rom_bytes_unchanged"] is True and t["mask_bytes_unchanged"] is True and t["no_uart_client"] is True and
         all(p0[k]=="0" for k in ("guest_resets","watchdog","HSI_late","HSI_lost","HSO_overwrite","uart_output","overruns","collisions")) and
         all(p0[k]=="1" for k in ("rom_bytes_unchanged","mask_bytes_unchanged","no_uart_client")),
         "complete one exact stimulus, virtual machine terminal from own native files and no loss")
    need(r["run_id"] not in {x["run_id"] for x in refs} and m["pins"]["launcher_module_sha256"]==MODULE and
        m["pins"]["rom_sha256"]==ROM and m["pins"]["mask_sha256"]==MASK and m["pins"]["worker_sha256"]==WORKER and
        m["pins"]["input_tape_sha256"]==TAPE and m["pins"]["scenario_sha256"]==SCENARIO_SHA and
        m["pins"]["qualification_receipt_sha256"]==REC and m["pins"]["qualification_raw_capture_sha256"]==ZIP,
        "new launcher namespace and exact worker+stock assets, not proof of freshness by itself")
    ev=m["evidence"]
    need((ev["map_id"],ev["cpu_addr_hex"],ev["row_index"],ev["column_index"],ev["target_call_id"],ev["axis_cd"],ev["axis_d2"],
          ev["old_new_restored_effective_raw"],ev["required_effective_reads"],ev["later_stock_axis_d2"],ev["later_stock_F482_reread_raw"])==
         ("F425","F482",5,1,1,66,30,[66,67,66],1,38,[66,66]) and
         ev["E597_observed_AF_PSW_or_branch_change"] is False,"narrow model evidence; later same-cell reread belongs to a distinct context")
    return p,t

def tests(g,r,A,B,vA,vB,refs,raw):
    neg={}
    def reject(name,call,txt):
        try:call()
        except ValueError as e:need(txt in str(e),"wrong refusal "+name+" "+str(e));neg[name]=str(e)
        else:raise ValueError("unexpected acceptance for "+name)
    def check(x):return check_projection(x,r,A,B,vA,vB,refs,normalized=False)
    c=copy.deepcopy(g);p=c["lanes"][1]["series"]["cell"][0];p["native_row"]["cpu_addr"]="f483";p["native_row"]["requested_addr"]="f483"
    reject("same stock RAW but neighboring F483 graph substituted",lambda:check(c),"must reopen exact native")
    c=copy.deepcopy(g);p=c["lanes"][1]["series"]["consumedAD"][0];p["source_member"]="A/native/ad_chain.csv"
    reject("correct E597 scalar moved to cross-run archive source",lambda:check(c),"must reopen exact native")
    c=copy.deepcopy(g);c["whole_state_rollback"]=True
    reject("success of restored view mislabeled complete rollback",lambda:check(c),"no false complete rollback")
    c=copy.deepcopy(g);c["lanes"][1]["lane_id"]=refs[1]["run_id"]
    reject("historical B labeled new treatment lane",lambda:check(c),"genuinely separate")
    f=io.BytesIO()
    with zipfile.ZipFile(io.BytesIO(raw)) as z,zipfile.ZipFile(f,"w",zipfile.ZIP_DEFLATED) as n:
        mb=parse(z.read("manifest.json"))
        c=copy.deepcopy(g);c["physical_units"]="DEGREES"
        gb=can(c);mb["files"]["graph.json"]=desc(gb)
        for k in z.namelist():
            b=gb if k=="graph.json" else can(mb) if k=="manifest.json" else z.read(k)
            n.writestr(k,b)
    reject("both self-rehashed inner payloads with original detached receipt",lambda:bind(f.getvalue(),r),"trusted detached export")
    return neg

def audit(a):
    fw=load(a.rom,ROM,32768);mask=load(a.mask,MASK,8192)
    q,refs,A,previous_B,t=stored_source(a.qual,fw,mask)
    src=a.app.resolve();assets=src/"f482_material";load(src/"f482_lesson.py",MODULE,128*1024)
    need(all((assets/"archived_control"/k).read_bytes()==v for k,v in A.items()),"same separately pinned archival control A installed")
    calc=predict(fw,mask)
    vA,_,_=evaluate("A",A,fw,calc["values"]["A"])
    if a.fixture:
        sys.path.insert(0,str(src))
        M=importlib.import_module("f482_lesson")
        with patch("subprocess.Popen",side_effect=AssertionError("no process")),patch("socket.socket",side_effect=AssertionError("no socket")):
            ss=M.snapshot(assets,a.rom,a.mask);p,_=M.live_pair(ss,previous_B);g=M.graph(ss,previous_B,p,NORM_ID)
        vB,_,_=evaluate("B",previous_B,fw,calc["values"]["B"])
        r=check_projection(g,NORM_ID,A,previous_B,vA,vB,refs)
        return {"scope":"HISTORICAL_QUALIFICATION_B_FIXTURE_NOT_FRESH","native_graph_verified":r,"no_VM":True}
    rec=parse(load(a.proof/"launcher_receipt.json",a.receipt_sha,16384))
    raw=load(a.proof/"capture.zip",a.capture_sha,1024*1024);f,m,g=bind(raw,rec)
    B={role:f["observed/"+role] for role in NEW_ROLES}
    binding(B,refs[1]["native"])
    need(B==previous_B and t==f["input_tape.csv"] and B["applied_inputs.csv"]==A["applied_inputs.csv"],
         "deterministic proof bytes match historical treatment output; identify new process separately")
    vB,_,_=evaluate("B",B,fw,calc["values"]["B"])
    lanes=check_projection(g,rec,A,B,vA,vB,refs)
    proc,terminal=verify_manifest(m,rec,f,refs,a)
    negatives=tests(g,rec,A,B,vA,vB,refs,raw)
    sys.path.insert(0,str(src))
    with patch("subprocess.Popen",side_effect=AssertionError("no process")),patch("socket.socket",side_effect=AssertionError("no socket")):
        M=importlib.import_module("f482_lesson")
        vr=M.verify_bundle(a.proof/"capture.zip",rec,a.rom,a.mask)
        need(vr["fresh_run"] is False and vr["new_run"] is False and
             vr["status"]=="VERIFIED_HOST_F482_LESSON_ARCHIVE_REOPENED","reopen always archive, no relabeling")
    return {"capture_sha256":a.capture_sha,"receipt_sha256":a.receipt_sha,"manifest_sha256":rec["manifest_sha256"],
        "graph_sha256":rec["graph_sha256"],"archived_A_id":refs[0]["run_id"],"run_id_at_capture":rec["run_id"],
        "historical_B_distinct_id":refs[1]["run_id"],"deterministic_nine_native_role_bytes_match_historical_B":True,
        "process_in_launcher_manifest":proc,"launcher_process_claim_requires_separate_http_witness":True,
        "terminal":terminal,"independent_graph_lanes":lanes,"native_B_independent_causal_path":vB,
        "negative_checks":negatives,"strict_crc_roles":15,"trusted_payload_hashes":14,"reopen_fresh_run":False,
        "no_duplicate_process_in_audit":0,"physical_transport":False}
def main():
    p=argparse.ArgumentParser(description=__doc__)
    for n in ("app","qual","rom","mask"):p.add_argument("--"+n,type=Path,required=True)
    p.add_argument("--fixture",action="store_true")
    p.add_argument("--proof",type=Path)
    p.add_argument("--capture-sha");p.add_argument("--receipt-sha")
    print(json.dumps(audit(p.parse_args()),sort_keys=True,indent=2))
if __name__=="__main__":main()

