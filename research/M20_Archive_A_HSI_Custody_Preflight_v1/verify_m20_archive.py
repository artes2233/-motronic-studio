"""Read pinned M18 refusal + prior A custody report. Running this cannot start a VM."""
import csv, hashlib,io,json,sys,zipfile
from dataclasses import replace
from pathlib import Path
import archive_custody as C

CHECKPOINT="e53640c3d28f8d9b67c2934b9bb9d90f0bd226fe033e20094c17fad68ad79459"
FORENSIC="8a338b30f871df65cdaee8c6a496381ffc4a923e093766c125242df3a393a5e0"
NEGATIVE_REVIEW="5de391fb97e5b545341509699191633f481362213506efae3b1596495c9d59f3"
need=C.require
def sh(b):return hashlib.sha256(b).hexdigest()
def grab(path,size,wanted):
    with path.open("rb") as f:b=f.read(size+1)
    need(len(b)==size and sh(b)==wanted,"M20_EXTERNAL_AUTHORITY")
    return b
def unique(pairs):
    z={}
    for k,v in pairs:
        need(k not in z,"M20_DUPLICATE_JSON_KEY");z[k]=v
    return z
def parse(b):return json.loads(b,object_pairs_hook=unique)
def by_id(files,n,k):
    rows={}
    for i,v in enumerate(csv.DictReader(io.StringIO(files["actual/failure_raw/"+n].decode("ascii")),delimiter=";"),2):
        j=int(v[k]);need(j==len(rows)+1,"M20_SEQUENCE_NOT_EXACT")
        rows[j]=(i,v)
    return rows
def sv(r,ks):
    return tuple(int(r[k]) for k in ks.split())

def collect(files,reported,independent):
    need(reported["m18_failed_checkpoint_sha256"]==independent["checkpoint_sha256"]==CHECKPOINT and
         reported["authorizes_B"] is independent["new_B_applied"] is independent["sealed_export_exists"] is False and
         reported["new_VM_runs"]==0 and reported["physical_sessions"]==0,"M20_NOT_A_SYNTHETIC_FRESH_CAPTURE")
    caps_identity=independent["ids"]
    e=C.Epoch(CHECKPOINT,**caps_identity)
    C.check_epoch(e)
    t=parse(files["actual/actual_http_transcript.json"])
    initial=[x for x in t if x["op"]=="start" and x["status"]==200]
    need(len(initial)==1 and all(initial[0]["response"][k]==v for k,v in caps_identity.items()) and t[-1]["status"]==503,
         "M20_ARCHIVE_SESSION_BINDING")
    review=independent["same_process"]
    external=parse(files["actual/external_proc.json"]);fail=parse(files["actual/failure_identity.json"])
    sc=external["snapshots"]
    need(len(sc)==independent["external_pidfd_alive_checkpoints"]==3 and
         all(p["process"]==review and p["pidfd_alive"] is True for p in sc) and
         fail["process"]==external["failure"]["process"]==initial[0]["response"]["process"]==review and
         fail["pidfd_exited"] is independent["external_pidfd_exited"] is True and
         external["failure"]["pidfd_exited"] is True and external["server_pid"]==review["parent_pid"],
         "M20_SOURCE_PIDFD_PROCESS_BIRTH")
    for n,h in independent["source_hashes"].items():
        need(sh(files["actual/failure_raw/"+n])==h,"M20_INDEPENDENT_MEMBER_SHA")
    steps=[v for v in t if v["op"] in ("advance","stage") and v["status"]==200]
    need(len(steps)==2 and [v["op"] for v in steps]==["advance","stage"],"M20_ONLY_ONE_UNAPPLIED_STAGE")
    success=[initial[0],*steps]
    req_nonce=initial[0]["request"]["request_nonce"]
    for i,(q,obs) in enumerate(zip(success,sc,strict=True)):
        response=q["response"];state=response["state"]
        need(all(response[k]==v for k,v in caps_identity.items()) and response["process"]==review and
             response["request_nonce"]==req_nonce and state["revision"]==obs["revision"]==i and
             all(state[k]==obs[k] for k in ("cycle","steps","sensor_seq","guest_fingerprint")),
             "M20_ORIGINAL_ACK_AND_PROC_WITNESS")
        if i:
            prior=success[i-1]["response"];assert_request=q["request"]
            need(all(assert_request[k]==v for k,v in caps_identity.items()) and
                 assert_request["revision"]==prior["state"]["revision"] and assert_request["pause_nonce"]==prior["pause_nonce"],
                 "M20_PRIOR_REVISION_AND_PAUSE_NONCE")
    prior=steps[-1]["response"];final_request=t[-1]["request"]
    need(t[-1]["op"]=="advance" and all(final_request[k]==v for k,v in caps_identity.items()) and
         final_request["revision"]==prior["state"]["revision"] and final_request["pause_nonce"]==prior["pause_nonce"],
         "M20_REFUSED_RESUME_FROM_ACTUAL_STAGED_EPOCH")
    a,staged=(v["response"]["state"] for v in steps)
    gc=list(csv.DictReader(io.StringIO(files["actual/failure_raw/group_commits.csv"].decode("ascii")),delimiter=";"))
    need(len(gc)==8 and sv(gc[6],"group half_period model_rpm last_ordinal")==(6,2000,2000,818) and
         sv(gc[7],"group origin queued_revision first_ordinal")==(7,1800000,2,819) and a["scheduled_events"]==staged["scheduled_events"]==818 and
         a["schedule_fingerprint"]==staged["schedule_fingerprint"]==gc[6]["prefix_fingerprint"] and
         a["guest_fingerprint"]==staged["guest_fingerprint"] and a["cycle"]==staged["cycle"] and
         a["steps"]==staged["steps"] and a["committed_groups"]==staged["committed_groups"]==7,
         "M20_SOURCE_COMMITTED_PREFIX_UNCHANGED")
    incoming=by_id(files,"sensor_applied.csv","ordinal")
    need(len(incoming)==818 and all(int(r["group"])<=6 for _,r in incoming.values()),
         "M20_NO_PROPOSED_B_INPUT_WAS_APPLIED")
    peripheral=by_id(files,"native_sensor.csv","seq")
    opcodes=by_id(files,"native_opcodes.csv","seq")
    def inp(k):
        _,d=incoming[k];need(d["due"]==d["actual"],"M20_REQUIRED_EXACT_INPUT_TICK")
        return C.Input(e,k,int(d["group"]),int(d["twice_position"]),int(d["actual"]),d["kind"],int(d["level"]),int(d["t1"]))
    fixtures=[];raw_joins=[]
    for g in reported["prior_A_to_A_boundaries"]:
        j=g["next_group"]
        require_group=sv(gc[j],"group origin half_period model_rpm queued_revision")
        need(require_group==(j,g["origin"],2000,2000,0) and int(gc[j]["first_ordinal"])==int(gc[j-1]["last_ordinal"])+1 and
             int(gc[j]["first_ordinal"]) in incoming,"M20_KNOWN_UNCHANGED_A_GROUP")
        captures=[];consumes=[];sources=[]
        for j,q in enumerate(g["tokens"]):
            n=int(q["source_ordinal"]);pin=inp(n)
            cap,h,p,st=q["capture_seq"],q["promote_seq"],q["read_seq"],q["opcode_seq"]
            qline,qr=peripheral[cap];hline,hr=peripheral[h];pline,pr=peripheral[p];sline,sr=opcodes[st]
            tv=(q["token"],n,q["raw_T1"],4)
            for r,k in ((qr,"Q"),(hr,"H"),(pr,"R")):
                need(r["kind"]==k and sv(r,"token source_ordinal raw tags")==tv,"M20_SOURCE_CUSTODY_ROW")
            need(int(qr["cycle"])==q["capture_tick"]==pin.tick and
                 int(pr["cycle"])==q["read_tick"] and pr["hold"]=="1" and pr["aux"]=="4" and pr["wsr"]=="0" and
                 pr["ppc"]==sr["pc"]==q["guest_pc"]==C.RING_PC and
                 int(pr["step"])+1==int(sr["step"]) and int(sr["pop_seq"])==p and sr["ring_addr_hex"]==q["ring_hex"],
                 "M20_SOURCE_NATIVE_RING_JOIN")
            captures.append(C.Capture(pin,q["token"],cap,h,int(hr["cycle"]),4,("HOLD_VALID","FIFO_HEAD")[j]))
            consumes.append(C.Consume(e,q["token"],n,p,int(pr["cycle"]),"ACTUAL_GUEST_HSI_TIME_READ",pr["ppc"],
                              int(pr["wsr"]),int(pr["aux"]),pr["hold"]=="1",int(pr["raw"]),int(pr["tags"]),st,int(sr["ring_addr_hex"],16),
                              int(sr["ring_raw"]),int(sr["ring_token"])))
            sources.append({"pin_line":incoming[n][0],"capture_line":qline,"promotion_line":hline,"read_line":pline,"opcode_line":sline})
        old_ordinal=captures[-1].input.ordinal
        first=old_ordinal+1
        next_edges=[];hsi=0
        for n,(_,row) in incoming.items():
            if n>=first:
                next_edges.append(inp(n));hsi+=(row["kind"]=="HSI1")
            if hsi==4:break
        need(next_edges and next_edges[0].tick==g["first_next_same_A_HSI_tick"],"M20_OLD_A_NEXT_EDGE")
        b=C.Boundary(e,g["old_group"],g["next_group"],g["origin"],2000,2000,old_ordinal,first,
                C.ARCHIVE_SCOPE,"NOT_SAMPLED_AT_PRIOR_ORIGIN",("HOLD_VALID","FIFO_HEAD"))
        fixture=(b,tuple(captures),tuple(next_edges),tuple(consumes))
        fixtures.append(fixture);raw_joins.append(sources)
    b6,c6,edges6,r6=fixtures[-1]
    resume=list(csv.DictReader(io.StringIO(files["actual/failure_raw/resumes.csv"].decode("ascii")),delimiter=";"))
    last=resume[-1]; old_step=a["steps"];old_cycle=a["cycle"]
    need(b6.current_group==6 and sv(last,"revision paused_step paused_cycle first_step native_cycle post_cycle")==
         (3,old_step,old_cycle,old_step+1,old_cycle,1553078) and last["executed_pc"]==last["paused_pc"]=="c342" and
         int(gc[6]["commit_cycle"])<old_cycle<b6.origin<r6[0].tick and
         sv(gc[6],"first_ordinal last_ordinal")== (703,818) and staged["queued_origin"]==1800000 and staged["queued_rpm"]==2500 and
         r6[-1].tick<staged["queued_origin"],"M20_G6_RESUMED_A_WHILE_B_INERT")
    cross={"mode":"SAME_PROCESS_A_TO_A_WITH_INERT_FUTURE_B_INTENT","A_group":6,"A_group_committed_cycle":int(gc[6]["commit_cycle"]),
           "A_group_first_last_ordinals":[703,818],"A_group_origin":b6.origin,"pause_stage_cycle":old_cycle,"last_paused_step":old_step,
           "first_resumed_step":old_step+1,"first_executed_pc":last["executed_pc"],"first_resumed_post_tick":int(last["post_cycle"]),
           "old_ring_reads":[{"token":r.token,"source_input_ordinal":r.source_ordinal,"tick":r.tick,"native_pc":r.pc} for r in r6],
           "inert_B_proposed_origin":staged["queued_origin"],"inert_B_applied":False,"frozen_prefix":a["schedule_fingerprint"]}
    return fixtures,raw_joins,cross

def negatives(f,reported):
    b,q,edges,read=f
    alias=c_source=replace(q[0].input,tick=q[0].input.tick-16*65536)
    need(alias.raw_t1==((alias.tick//16)&65535),"M20_TEST_ALIAS_NOT_REAL_MATH")
    fakes=[
        ("B_SCOPE",replace(b,archived_mode="FRESH_B"),q,edges,read),
        ("B_SETTING",replace(b,next_half=1600),q,edges,read),
        ("IRQ_IS_NOT_OCCUPANCY",replace(b,irq_evidence="INFERRED_0x44"),q,edges,read),
        ("IRQ_IS_NOT_GUEST_READ",b,q,edges,(replace(read[0],kind="ACTUAL_IRQ_ENTRY"),read[1])),
        ("EPOCH_SWAP",b,q,edges,(replace(read[0],epoch=replace(b.epoch,launcher_nonce="0"*48)),read[1])),
        ("HOLD_FIFO_SWAP",b,(q[1],q[0]),edges,read),
        ("DUP_TOKEN_SAME_EPOCH",b,(q[0],replace(q[1],token=q[0].token)),edges,read),
        ("WRAPPED_T1_SAME_RAW_WRONG_CAPTURE",b,(replace(q[0],input=c_source),q[1]),edges,read),
        ("SOURCE_ORDINAL_TRANSPLANT",b,(replace(q[0],input=replace(q[0].input,ordinal=q[1].input.ordinal)),q[1]),edges,read),
        ("SERVICE_REORDER",b,q,edges,(read[1],read[0])),
        ("FIFO_PROMOTE_BEFORE_HOLD_CONSUMED",b,(q[0],replace(q[1],native_promote_seq=read[0].native_seq)),edges,read),
        ("P23_NOT_HSI",b,q,(replace(edges[0],pin="P23"),)+edges[1:],read),
        ("SKIPPED_HSI",b,q,(edges[0],edges[2])+edges[2:],read),
        ("TIE_REVERSED",b,q,edges[:2]+(edges[3],edges[2])+edges[4:],read),
        ("ABSENT_P23_TIE",b,q,tuple(x for x in edges if x.pin!="P23"),read),
        ("SHIFTED_GROUP_ORIGIN",replace(b,origin=b.origin+2),q,edges,read),
        ("READ_WSR15_HSO_NOT_HSI",b,q,edges,(replace(read[0],wsr=15),read[1])),
        ("READ_OTHER_REGISTER",b,q,edges,(replace(read[0],hsi_register=5),read[1])),
        ("READ_FROM_INVALID_HOLD",b,q,edges,(replace(read[0],hold_valid_at_read=False),read[1])),
        ("FLOAT_ORIGIN_ALIAS",replace(b,origin=float(b.origin)),q,edges,read),
        ("THIRD_UNKNOWN_CAPTURE",b,q+(q[0],),edges,read),
        ("COHERENT_READ_RING_RELABELLING",b,q,edges,(replace(read[0],ring_token=q[1].token,ring_address=0x2e),read[1])),
        ("A_POP_NOT_TRACEABLE_BEFORE_ALIGNMENT",b,q,edges,(replace(read[0],tick=edges[-1].tick),read[1])),
        ("DUPLICATE_NATIVE_POP",b,q,edges,(read[0],replace(read[1],native_seq=read[0].native_seq))),
        ("ZERO_CAPTURE_AND_HOLD_FLAGS_PRETEND_CLEAR",replace(b,native_order=()),q,edges,read),
    ]
    denied={}
    for name,x,a,c,r in fakes:
        try:C._check_archive_shape(x,a,c,r)
        except ValueError as ex:denied[name]=str(ex)
        else:raise ValueError("M20_ACCEPTED_FORGERY:"+name)
    try:parse(b'{"authorizes_B":false,"authorizes_B":true}')
    except ValueError as ex:denied["DUPLICATE_SCOPE_JSON"]=str(ex)
    else:raise ValueError("M20_AMBIGUOUS_JSON_ACCEPTED")
    return denied

def main():
    archive,report,audit=map(Path,sys.argv[1:])
    q=grab(archive,69036,CHECKPOINT);r=parse(grab(report,10980,FORENSIC));a=parse(grab(audit,5400,NEGATIVE_REVIEW))
    with zipfile.ZipFile(io.BytesIO(q)) as z:
        names=z.namelist()
        need(len(names)==len(set(names))==21 and z.testzip() is None,"M20_FROZEN_ARCHIVE_SHAPE")
        files={k:z.read(k) for k in names}
    fs,joins,cross=collect(files,r,a)
    accepted=[{**C._check_archive_shape(*f),"raw_source_lines":j} for f,j in zip(fs,joins,strict=True)]
    need([v["group"] for v in accepted]==list(range(2,7)) and len(accepted)==5 and
         not any(v["allows_live_switch"] for v in accepted),"M20_REQUIRE_UNCHANGED_A_ONLY")
    s=r["g4_to_g5_direct_selected_divisor"]
    need(s["E052_divisor"]==5000 and s["E05B_4472_raw"]==8000 and s["later_direct_selected_token"]==292 and
         s["old_tokens_written_to_ring"]==[289,290],"M20_STEADY_A_NOT_B")
    denied=negatives(fs[3],r)
    print(json.dumps({"status":"PASS_ARCHIVAL_A_ONLY_NOT_B","source_sha256s":{
      "checkpoint":CHECKPOINT,"architect_forensic":FORENSIC,"independent_negative":NEGATIVE_REVIEW},
      "unchanged_A_five_boundaries":accepted,"synthetic_refusals":denied,"confirmed_old_ring_reads":10,
      "direct_old_only_E052_E05B":s,"cross_stage_g6":cross,"frozen_M18_refusal_preserved":True,"fresh_B_native_evidence":False,
      "prior_committed_prefix_verified":True,"independent_pidfd_birth_and_exit_verified":True,
      "public_authority":"ONLY_FIXED_EXTERNAL_CHECKPOINT_AND_FIXED_ARCHIVE_WITNESS_DIGESTS",
      "new_VM_runs":0,"archive_replay_authorizes_B":False},sort_keys=True,indent=2))
if __name__=="__main__":main()
