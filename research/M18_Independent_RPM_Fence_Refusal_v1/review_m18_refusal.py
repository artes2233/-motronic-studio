#!/usr/bin/env python3
"""Independent read-only check of one M18 virtual refusal. Does not import a worker, server or release verifier."""
import argparse, csv, hashlib, io, json, re, sys, zipfile
from bisect import bisect_right
from collections import Counter, deque
from copy import deepcopy
from pathlib import Path

ARCHIVE="e53640c3d28f8d9b67c2934b9bb9d90f0bd226fe033e20094c17fad68ad79459"
ELF="4f65aa47dd763d14123f71adbaa208c773cafb5ba127b907738ee1d78f5c71a0"
HTML="a3874450501a14863c3e81c1d10d85252b2cbcb025fe96a592dbf76a13a26647"
HOST="c90db57be4d06223f8e2d56868c6d1feff4b1cb4ff126e411b1550c81390fce0"
L="actual/failure_raw/"
SHA=lambda b:hashlib.sha256(b).hexdigest()
IDs=("job_id","run_id","launcher_nonce")
P23PC={("e1ab",0):"e1ae",("e1ab",1):"e1b8",("e1c2",0):"e1c5",("e1c2",1):"e1de"}

def need(b,why):
    if not b:raise ValueError(why)
def j(b):
    def strict(xs):
        d=dict(xs);need(len(d)==len(xs),"JSON_DUPLICATE");return d
    return json.loads(b,object_pairs_hook=strict)
def rowints(row,*k):return tuple(int(row[x]) for x in k)
def rows(b):
    s=b.decode("ascii");need(s.endswith("\n") and "\r" not in s,"CSV_SHAPE")
    rd=csv.DictReader(io.StringIO(s),delimiter=";");res=list(rd)
    need(len(set(rd.fieldnames))==len(rd.fieldnames) and all(None not in x and None not in x.values() for x in res),"CSV_ROLE_WIDTH")
    return res
def keys(x,*names):return {n:x[n] for n in names}
def exact_archive(p):
    b=p.read_bytes();need(len(b)==69036 and SHA(b)==ARCHIVE,"CHECKPOINT_OUT_OF_BAND_SHA")
    with zipfile.ZipFile(io.BytesIO(b)) as z:
        nn=z.namelist();need(len(nn)==len(set(nn))==21 and z.testzip() is None,"CRC_OR_ZIP_ROLE_DUPLICATE")
        need(all(re.fullmatch(r"[A-Za-z0-9_/.-]+",n) is not None and ".." not in n.split("/") for n in nn),"ZIP_ROLE_PATH")
        f={n:z.read(n) for n in nn}
    ledger=dict(line.split("  ",1)[::-1] for line in f["SHA256SUMS.txt"].decode("ascii").splitlines())
    need(set(ledger)==set(f)-{"SHA256SUMS.txt"} and all(SHA(f[n])==d for n,d in ledger.items()),"CHECKPOINT_MEMBER_SHA")
    need(not any(n.endswith(("capture.zip","manifest.json","graph.json","launcher_receipt.json")) for n in nn),"MUST_NOT_BE_A_SEALED_CAPTURE")
    return f

def schedule_groups():
    p=[]; groups=[]; hsh=0xcbf29ce484222325
    for g in range(8):
        o=120000+240000*g;half=2000 if g<7 else 1600
        spec=[(2*i,0,i%2) for i in range(1,117)]+([(6,1,0),(11,1,1)] if g%2 else [])
        first=len(p)+1
        for w,pin,v in sorted(spec):
            t=o+w*half//2
            ordinal=len(p)+1
            for x in (ordinal,g,w,t,pin,v):
                for byte in x.to_bytes(4,"little"):
                    hsh=((hsh^byte)*0x100000001b3)&0xffffffffffffffff
            p.append((ordinal,g,w,t,pin,v))
        groups.append((g,o,half,2000 if g<7 else 2500,0 if g==0 else o-8000,0 if g<7 else 2,first,len(p),f"{hsh:016x}"))
    return p,groups

def validate_pins(d,p):
    need(len(d)==818,"ADMITTED_ONLY_OLD_PREFIX_NO_B_PIN")
    before={0:0,1:1};t2=0;last_step=0
    for r,(i,g,w,t,k,v) in zip(d,p,strict=False):
        need(rowints(r,"ordinal","group","twice_position","level","due","actual","t1","t2_pre","t2_post","pin_pre","pin_post")==
             (i,g,w,v,t,t,(t//16)&65535,t2,t2+(k==0),before[k],v) and
             r["kind"]==("HSI1","P23")[k] and before[k]!=v and last_step<=int(r["step"]), "OLD_PIN_OR_T1_T2_SOURCE")
        t2+=k==0;before[k]=v;last_step=int(r["step"])
    need(t2==812 and before=={0:0,1:1},"END_OLD_INPUTS")
    return t2

def replay_fifo(rows_,p,fence_cycle):
    timings=[120000+i*240000 for i in range(8)]
    prefix={}; qi=deque(); held=0; ext=0; tokens={}; knds=Counter(); prev=-1; position=0
    def snapshot():
        return {"held":held,"queued":list(qi),"extra":ext}
    p23=[(t,i,v) for i,g,w,t,k,v in p if k==1 and i<=818]
    p23ticks=[e[0] for e in p23]
    for i,r in enumerate(rows_,1):
        seq,t,raw,tags,aux,wsr,dep,tk,src,flow=rowints(r,"seq","cycle","raw","tags","aux","wsr","depth","token","source_ordinal","inflight")
        need(seq==i and prev<=t<fence_cycle and (t//16)&65535==int(r["t1"]),"NATIVE_EVENT_ORDER")
        prev=t
        while position<len(timings) and timings[position]<t:
            prefix[position]=snapshot();position+=1
        k=r["kind"]; knds[k]+=1
        if k=="Q":
            need(tk==len(tokens)+1 and 1<=src<=818 and p[src-1][3:]==(t,0,0) and src==flow and tags==4 and raw==int(r["t1"]),
                 "HSI_FALL_RAW_NATIVE_SOURCE")
            tokens[tk]=(src,raw,tags);qi.append(tk)
        elif k=="H":
            need(qi and qi[0]==tk and not held and tokens[tk]==(src,raw,tags),"HSI_HOLD_FROM_SAME_CAPTURE")
            qi.popleft();held=tk
        elif k=="R":
            need(tk==held and tk and tokens[tk]==(src,raw,tags) and wsr!=15 and aux==4,"NATIVE_HSI_REG_READ")
            held=0
        elif k=="P":
            iz=bisect_right(p23ticks,t);want=p23[iz-1] if iz else (0,0,1)
            need(src==want[1] and tags==want[2] and bool(raw&8)==bool(tags) and not tk and aux==16 and wsr==0,"P23_NATIVE_PORT_SOURCE")
        elif k=="I":
            need(tags in (2,10,14) and not tk and not src,"NATIVE_IRQ_EVENT")
        else:need(k=="Z" and not held and not tk and not src,"NO_CAPTURE_LOSS_OR_UNSUPPORTED_EVENT")
        need(dep==len(qi),"ACTUAL_NATIVE_DEPTH")
    while position<len(timings):
        prefix[position]=snapshot();position+=1
    return prefix,tokens,knds

def graph_absence_and_state(f):
    logs=j(f["actual/actual_http_transcript.json"])
    need([(x["op"],x["status"]) for x in logs]==[("start",409),("start",200),("export",409),("/api/mvp03/f482-lesson/run",409),
             ("advance",200),("stage",409),("stage",409),("stage",200),("advance",503)],"ACTUAL_HTTP_ROUTE_ORDER")
    for x in logs:
        h=SHA(json.dumps(x["response"],ensure_ascii=False,allow_nan=False,separators=(",",":")).encode())
        need(h==x["actual_response_sha256"],"ACTUAL_HTTP_RESPONSE_BYTES")
    err=[x["response"]["error"] for x in logs if x["status"]!=200]
    need(err==["RPM_START_EXACT_FIELDS","RPM_EXPORT_REQUIRES_SEAL","PAUSE_RELEASE_BEFORE_SWITCHING","RPM_REQUEST_EXACT_FIELDS","RPM_STALE_REVISION","PAUSE_WORKER_OR_PROOF_FAILED"],"FAIL_CLOSED_HTTP")
    yes=[logs[i]["response"] for i in (1,4,7)]; req=[logs[i]["request"] for i in (1,4,7,8)]
    proc=yes[0]["process"]; bind=keys(yes[0],*IDs); ext=j(f["actual/external_proc.json"]); fail=j(f["actual/failure_identity.json"])
    need(proc==fail["process"] and proc["pid"]==14 and proc["parent_pid"]==ext["server_pid"]==13 and
         proc["kernel_start_ticks"]==193281 and proc["exe_sha256"]==ELF and fail==ext["failure"] and fail["pidfd_exited"] and
         fail["status"]=="FAILED_UNSEALED_NO_FRESH_GRAPH" and ext["exit"] is ext["preseal_raw"] is None,"EXTERNAL_PIDFD_REFUSAL")
    need(len(ext["snapshots"])==3 and not ext["observer_error"],"EXTERNAL_STOPS")
    noadvance=("cycle","steps","sensor_seq","opcode_seq","pc_hex","pid","model_rpm","changes","committed_groups","scheduled_events",
        "applied_events","next_origin","schedule_fingerprint","guest_fingerprint")
    st=[a["state"] for a in yes]
    need(rowints(st[0],"revision","cycle","steps","model_rpm","committed_groups","scheduled_events","applied_events")==(0,0,0,2000,1,116,0) and
         rowints(st[1],"revision","cycle","steps","model_rpm","committed_groups","scheduled_events","applied_events")==(1,1553022,117521,2000,7,818,702) and
         keys(st[1],*noadvance)==keys(st[2],*noadvance) and
         rowints(st[2],"revision","queued_rpm","queued_group","queued_origin","queued_committed")== (2,2500,7,1800000,0),"STAGED_NOT_APPLIED")
    pnonce=yes[1]["pause_nonce"]; challenge=j(f["actual/live_choice_after_pause.json"])
    need(int(pnonce[-1],16)%2==1 and keys(challenge,"source_pause_nonce","source_revision","model_rpm")=={"source_pause_nonce":pnonce,"source_revision":1,"model_rpm":2500}
         and keys(req[2],"expected_old_model_rpm","new_model_rpm")=={"expected_old_model_rpm":2000,"new_model_rpm":2500},"CHALLENGE_RUNTIME_ORIGIN")
    need(len({x["pause_nonce"] for x in yes})==3 and all(x["process"]==proc and keys(x,*IDs)==bind and x["request_nonce"]==req[0]["request_nonce"] for x in yes),
         "SESSION_NAMESPACE")
    for i,x in enumerate(req[1:]):
        need(keys(x,*IDs)==bind and x["revision"]==i and x["pause_nonce"]==yes[i]["pause_nonce"],"CURRENT_REVISION_AND_NONCE")
    need(req[1]["target_model_cycle"]==1553003 and req[3]["target_model_cycle"]==2755201,"EXACT_ADVANCE_REQUEST")
    for idx,(snap,c) in enumerate(zip(ext["snapshots"],rows(f[L+"boundaries.csv"]),strict=True)):
        need(all(c[k]==str(v) for k,v in st[idx].items()) and snap["process"]==proc and snap["pidfd_alive"] and snap["proc_state"]=="S" and
             snap["argv_roles"]==["stock-paused-rpm-observer","stock-b25-rom","stock-b25-mask","initial_tape.csv","observed","5401019"] and
             keys(snap,"revision","cycle","steps","sensor_seq","guest_fingerprint")==keys(st[idx],"revision","cycle","steps","sensor_seq","guest_fingerprint"),"SAME_PROCESS_NATIVE_BOUNDARY")
    need(f[L+"summary.txt"]==b"" and f[L+"worker.stderr"]==b"RPM_FENCE_NATIVE_PENDING_OR_PIN\n" and
         fail["stderr"]==f[L+"worker.stderr"].decode() and fail["safe_fences"]==f[L+"safe_fences.csv"].decode(),"UNSEALED_WORKER_FENCE")
    roles={n[len(L):] for n in f if n.startswith(L)}
    need(roles==set(fail["source"]) and all(x=={"bytes":len(f[L+n]),"sha256":SHA(f[L+n])} for n,x in fail["source"].items()),"CAPTURED_RAW_ROLES")
    composed=j(f["preflight/composed.json"])
    need((composed["START_RU.html"],composed["serve.py"],composed["paused_rpm_worker"])==(HTML,HOST,ELF),"EXACT_CANDIDATE_BUILD")
    return proc,bind,err,st

def native_prefix(f,p,sr):
    all_=rows(f[L+"native_opcodes.csv"]); io_rows=rows(f[L+"native_sensor.csv"])
    n=len(all_); need(n==348,"NATIVE_OPCODE_COUNTER")
    branches=Counter(); div=None;delta=None;stock=[];ring=0
    ticks=[t for i,g,w,t,k,v in p[:818] if not k]
    for i,r in enumerate(all_,1):
        pc=r["pc"]; t,u=rowints(r,"cycle","post")
        need(rowints(r,"seq","t1","t2")== (i,(u//16)&65535,bisect_right(ticks,u)) and t<1800000,"PREFIX_OPCODE_T1_T2")
        if pc=="dfcf" and r["pop_seq"]!="0":
            v=io_rows[int(r["pop_seq"])-1];need((v["kind"],v["ppc"],v["token"],v["raw"])==("R","dfcf",r["ring_token"],r["ring_raw"]),"NATIVE_RING_FROM_FIFO")
            ring+=1
        if pc in ("e1ab","e1c2"):
            v=io_rows[int(r["port_seq"])-1];need(v["ppc"]==pc and v["kind"]=="P" and int(v["step"])+1==int(r["step"]) and
                 r["next_pc"]==P23PC[(pc,int(v["tags"]))],"ACTUAL_P23_BRANCH")
            branches[f'{pc}:{v["tags"]}']+=1
        if pc=="e027":
            a,b,d=rowints(r,"r2a_pre","w4466_pre","r3c_post");need((a-b)&65535==d,"ACTUAL_PERIOD_SUBTRACT");delta=(i+1,d)
        if pc=="e052":
            a,b,d,q,rem=rowints(r,"r40_pre","r42_pre","r3c_pre","r40_post","r42_post");d0=a+65536*b
            need(delta and divmod(d0,d)==(q,rem) and q==8000 and d0==40000000 and d==delta[1]==5000,"ACTUAL_DVR_STOCK_PERIOD")
            div=(i+1,d0,d,q,rem,delta[0])
        if pc=="e05b":
            need(div and int(r["w4472_post"])==int(r["r40_pre"])==div[3]==8000,"ORIGINAL_4472_STORE")
            stock.append({"store_line":i+1,"store_cycle":t,"divu_line":div[0],"delta_line":div[5],"dividend":div[1],"divisor":div[2],"RAW":div[3],"remainder":div[4]})
            div=None
    need(stock and branches and ring and sr==all_[:298][-1]["seq"],"REAL_STOCK_NATIVE_SINKS_BEFORE_FAILURE")
    return stock,dict(branches),ring

def report(f):
    proc,bind,errors,st=graph_absence_and_state(f)
    p,groups=schedule_groups()
    for r0,x in zip(rows(f[L+"group_commits.csv"]),groups,strict=True):
        need(rowints(r0,"group","origin","half_period","model_rpm","commit_cycle","queued_revision","first_ordinal","last_ordinal")==x[:-1]
             and r0["prefix_fingerprint"]==x[-1],"IMMUTABLE_GROUP_COMMIT")
    pp=rows(f[L+"sensor_applied.csv"]); t2=validate_pins(pp,p)
    resume=rows(f[L+"resumes.csv"])
    need(len(resume)==2 and rowints(resume[1],"revision","paused_step","paused_cycle","paused_sensor_seq","first_step","native_cycle","post_cycle")==
         (3,117521,1553022,1131,117522,1553022,1553078) and resume[1]["paused_pc"]==resume[1]["executed_pc"]=="c342","SAME_CHILD_RESUMED_NO_RESTART")
    stage,=rows(f[L+"rpm_stages.csv"])
    need(rowints(stage,"revision","stage_cycle","old_rpm","new_rpm","group","origin","preserved_events")== (2,1553022,2000,2500,7,1800000,818) and
         stage["prefix_fingerprint"]==groups[6][-1]==st[2]["schedule_fingerprint"],"EXACT_STAGE_PREFIX")
    fence,=rows(f[L+"safe_fences.csv"])
    need(rowints(fence,"revision","group","origin","observed","step","old_rpm","new_rpm","last_ordinal","first_ordinal","last_tick","first_tick",
                 "fifo_depth","hold_valid","hold_tags","extra","extra_tags","pending_irq","pending1","hsi_due","hsi1","p23","t1","t2","quiet")==
         (2,7,1800000,1800000,135717,2000,2500,818,819,1792000,1801600,1,1,4,0,0,2,68,1788016,0,1,46964,812,0)
         and fence["ppc"]=="dae1" and (int(fence["pending1"])&0x44)==0x44,"NATIVE_REFUSAL_FENCE_SOURCE")
    ns=rows(f[L+"native_sensor.csv"]); prefix,tokens,cnt=replay_fifo(ns,p,1800000)
    need(len(ns)==1311 and cnt=={"Q":406,"H":405,"R":404,"I":78,"P":16,"Z":2} and prefix[7]=={"held":405,"queued":[406],"extra":0} and
         tokens[405]==(816,46214,4) and tokens[406]==(818,46464,4) and rowints(ns[-2],"seq","cycle")==(1310,1788016) and
         rowints(ns[-1],"seq","cycle")==(1311,1792000) and int(ns[-1]["step"])==135134,"GENUINE_OLD_HOLD_AND_TAIL")
    need(all(prefix[gi]["held"] and len(prefix[gi]["queued"])==1 and not prefix[gi]["extra"] for gi in range(2,8)) and
         prefix[1]=={"held":0,"queued":[],"extra":0},"REPEATED_OBSERVED_PREFIX_BUSY")
    stock,branches,ring=native_prefix(f,p,str(st[1]["opcode_seq"]))
    need(stock[-1]["store_line"]==347 and stock[-1]["divu_line"]==346 and stock[-1]["delta_line"]==343,"LAST_STOCK_NATIVE")
    neg={}
    def rejects(name,why,run):
        try:run()
        except ValueError as ex:
            need(str(ex)==why,"EARLY_UNRELATED_REFUSAL:"+name+":"+str(ex));neg[name]=why
        else:need(False,"UNSAFE_ACCEPT:"+name)
    a=deepcopy(ns);a[-2]["source_ordinal"]="818"
    rejects("same_RAW_and_seq_foreign_hold_ordinal","HSI_HOLD_FROM_SAME_CAPTURE",lambda:replay_fifo(a,p,1800000))
    a=deepcopy(ns);a[-1]["raw"]="46214"
    rejects("same_case_reused_previous_timer_value","HSI_FALL_RAW_NATIVE_SOURCE",lambda:replay_fifo(a,p,1800000))
    rejects("any_first_B_application_even_with_valid_shape","ADMITTED_ONLY_OLD_PREFIX_NO_B_PIN",lambda:validate_pins(pp+[deepcopy(pp[-1])],p))
    a=deepcopy(pp);a[-1]["t2_post"]="811"
    rejects("nonincrementing_t2_at_final_old_edge","OLD_PIN_OR_T1_T2_SOURCE",lambda:validate_pins(a,p))
    return {
        "status":"PASS_REFUSAL_VERIFIED_NOT_LIVE_RPM_SUCCESS","checkpoint_sha256":ARCHIVE,"scope":"ONE_ABORTED_LINUX_ORIGINAL_B25_VIRTUAL_ATTEMPT",
        "fresh_success":False,"new_B_applied":False,"restoration_observed":False,"sealed_export_exists":False,
        "new_VM_executions_by_auditor":0,"physical":"UNTESTED_NO_PHYSICAL_CONCLUSIONS","same_process":proc,
        "accepted_start_count":1,"external_pidfd_alive_checkpoints":3,"external_pidfd_exited":True,"ids":bind,"http_denials":errors,
        "native_resume":{"revision":3,"last_paused_step":117521,"first_resumed_step":117522,"paused_cycle":1553022,"first_executed_pc":"c342","post_cycle":1553078},
        "applied_A_prefix":{"count":818,"HSI1_edges":t2,"P23_changes":6,"last_cycle":1792000},"aborted_at_model_cycle":1800000,
        "aborted_at_step":135717,"pc_at_fence":"dae1","pending1_raw":68,"pending_irq_raw":2,"B_preset_after_pause":2500,
        "B_schedule_committed_but_not_applied":{"at":1792000,"group":7,"first_planned_ordinal":819,"first_planned_cycle":1801600},
        "confirmed_native_old_hsi_sources":{"held":{"token":405,"input_ordinal":816,"input_cycle":1788000,"promotion_cycle":1788016,"RAW_T1":46214,"native_rows":[1310,1311]},
        "queue":{"token":406,"input_ordinal":818,"input_cycle":1792000,"RAW_T1":46464,"native_row":1312}},
        "old_frontier_fifo_only_reconstruction":{"observed_busy_groups":list(range(2,8)),
         "samples":[{"group":i,"origin":120000+i*240000,**prefix[i]} for i in sorted(prefix)],
         "g1_hsi_empty_but_before_authorized_stage_and_pending_irq_bits_unobserved":True,
         "other_branches_or_later_reachability_not_qualified":True},
        "actual_native_events":dict(cnt),"actual_native_opcode_rows":348,"stock_RAW8000_count":len(stock),"last_original_A_8000":stock[-1],
        "native_p23_branch_counts":branches,"native_dfcf_real_reads":ring,
        "source_hashes":dict(sorted((n[len(L):],SHA(x)) for n,x in f.items() if n.startswith(L))),
        "synthetic_semantic_refusals":neg}
if __name__=="__main__":
    cli=argparse.ArgumentParser(description=__doc__);cli.add_argument("negative_checkpoint",type=Path);a=cli.parse_args()
    try:print(json.dumps(report(exact_archive(a.negative_checkpoint)), indent=2, sort_keys=True))
    except (ValueError, KeyError, IndexError, OSError, zipfile.BadZipFile) as e:
        print("REFUSED:",e,file=sys.stderr);sys.exit(2)
