"""Reopen a sealed paused capture without starting a native process."""
from bisect import bisect_left
import argparse,io,re,stat,zipfile
from pathlib import Path
import fresh_bridge as F
import adc2_profile as A
import engine_profile as E
import paused_contract as C

need=C.need
META=("schema","profile",*C.IDS,"request_nonce","rom_sha256","mask_sha256","worker_sha256","worker_source_sha256",
      "initial_tape_sha256","process")
RECEIPT_KEYS=("schema","profile",*C.IDS,"request_nonce","process","manifest_sha256","export_sha256")
HROW=("op","request","private_input_frame","private_output_frame","next_pause_nonce","elapsed_ns","process")

def validate_history(meta,hist):
    C.check_keys(meta,META,"PAUSE_SESSION_MANIFEST_KEYS");C.id_check(meta);C.proc_check(meta["process"])
    C.hex32(meta["request_nonce"],"PAUSE_SESSION_REQUEST_NONCE")
    need(meta["schema"]==C.SESSION and meta["profile"]==C.PROFILE and
         (meta["rom_sha256"],meta["mask_sha256"],meta["worker_sha256"],meta["worker_source_sha256"],meta["initial_tape_sha256"])==
         (F.ROM_SHA,F.MASK_SHA,C.WORKER,C.SOURCE,C.BASE_TAPE),"PAUSE_SESSION_PINS")
    need(type(hist) is list and 3<=len(hist)<=C.MAX_COMMANDS+1,"PAUSE_HISTORY_LENGTH")
    states=[];pairs=[];pending=None;adv=[];seen=set();last_ns=-1;nonce=None
    pid=meta["process"]["pid"]
    for i,r in enumerate(hist):
        C.check_keys(r,HROW,"PAUSE_HISTORY_ROW_KEYS")
        need(r["process"]==meta["process"],"PAUSE_ONE_CHILD_IDENTITY")
        elapsed=C.integer(r["elapsed_ns"],0,120_000_000_000,"PAUSE_HISTORY_ELAPSED_BOUND")
        need(elapsed>last_ns,"PAUSE_NONMONOTONIC_WALL_OBSERVATION")
        last_ns=elapsed
        new=C.decode_frame(r["private_output_frame"],pid)
        n=C.hex32(r["next_pause_nonce"],"PAUSE_HISTORY_REVISION_NONCE")
        need(n not in seen,"PAUSE_HISTORY_REUSED_REVISION_NONCE")
        seen.add(n)
        op=r["op"];body=r["request"]
        if not i:
            C.start_check(body)
            need(op=="start" and body["request_nonce"]==meta["request_nonce"] and r["private_input_frame"] is None and
                 {k:new[k] for k in ("status","revision","cycle","steps","pc_hex","native_seq","pending","applied_pairs","raw0","raw2","sample_seen")}
                 =={"status":"READY","revision":0,"cycle":0,"steps":0,"pc_hex":"2080","native_seq":9,
                    "pending":0,"applied_pairs":0,"raw0":C.BASE[0],"raw2":C.BASE[2],"sample_seen":0},"PAUSE_READY_PREIMAGE")
        else:
            need(op in ("status","advance","stage","seal") and (op=="seal")== (i==len(hist)-1),"PAUSE_HISTORY_COMMAND_ORDER")
            prev=states[-1]
            msg=C.request_frame(op,body,meta,prev,nonce,len(pairs))
            need(msg==r["private_input_frame"],"PAUSE_PRIVATE_INPUT_MISMATCH")
            C.next_state(op,prev,new,pending,body)
            if op=="stage":
                pending={k:body[k] for k in C.STAGE_FIELDS}
                pairs.append({**pending,"revision":i,"queued_cycle":prev["cycle"],"queued_pc":prev["pc_hex"]})
            if op=="advance":
                adv.append((i,prev,new))
                if pending is not None and not new["pending"]:pending=None
        nonce=n;states.append(new)
    need(len(pairs) in (1,2) and pending is None and len(adv)>=2 and states[-1]["status"]=="SEALED","PAUSE_REQUIRED_ACTIONS")
    return states,pairs,adv

def command_sources(files,states,pairs,adv):
    bounds=list(F.csvrows(files["observed/live_boundaries.csv"],C.BOUNDARY_CSV))
    need(len(bounds)==len(states),"PAUSE_BOUNDARY_ROWS")
    for line,d in bounds:
        r=states[line-2]
        need(d=={k:str(r[k]) for k in d},"PAUSE_NATIVE_BOUNDARY_MISMATCH")
    resumes=list(F.csvrows(files["observed/live_resume.csv"],C.RESUME_CSV))
    need(len(resumes)==len(adv),"PAUSE_RESUME_COUNT")
    for (line,x),(rev,pre,post) in zip(resumes,adv):
        need(x["revision"]==str(rev) and x["from_step"]==str(pre["steps"]) and x["from_cycle"]==str(pre["cycle"])
             and x["from_pc_hex"]==pre["pc_hex"] and x["from_native_seq"]==str(pre["native_seq"]) and
             F.dec(x["first_done_step"],pre["steps"]+1,pre["steps"]+1)<=post["steps"] and
             F.dec(x["first_done_cycle"],pre["cycle"]+1,post["cycle"])>pre["cycle"] and
             F.dec(x["first_done_native_seq"],pre["native_seq"],post["native_seq"])>=pre["native_seq"],
             "PAUSE_RESUME_FIRST_STEP")
        F.hexa(x["executed_pc_hex"]);F.hexa(x["next_pc_hex"])
    source=list(F.csvrows(files["observed/live_inputs.csv"],C.INPUT_CSV))
    need(len(source)==4*len(pairs),"PAUSE_QUEUE_APPLY_LEDGER_COUNT")
    inputs={}
    for i,p in enumerate(pairs):
        group=source[4*i:4*i+4];rev=p["revision"]
        following=next((after for k,_,after in adv if k>rev and after["applied_pairs"]==i+1),None)
        need(following is not None,"PAUSE_PAIR_LACKS_RESUME")
        for j,(line,row) in enumerate(group):
            ch=2*(j%2);stage="QUEUED" if j<2 else "APPLIED"
            expect={"event":stage,"revision":str(rev),"queued_tick":str(p["queued_cycle"]),
                    "target_tick":str(p["target_model_cycle"]),"channel":str(ch),
                    "old_raw10":str(p["expected_old_adc"+str(ch)]),"new_raw10":str(p["new_adc"+str(ch)])}
            need(all(row[k]==v for k,v in expect.items()),"PAUSE_STAGE_VS_SOURCE")
            if j<2:
                need(row["actual_tick"]==str(p["queued_cycle"]) and row["native_seq"]=="0" and
                     row["pc_hex"]==p["queued_pc"],"PAUSE_QUEUED_NOT_APPLIED")
            else:
                t=p["target_model_cycle"]
                actual=F.dec(row["actual_tick"],t,min(t+F.OVERSHOOT_GUARD,following["cycle"]))
                s=F.dec(row["native_seq"],states[rev]["native_seq"]+1,following["native_seq"]);F.hexa(row["pc_hex"])
                inputs[(ch,t)]={"ledger_line":line,"actual_model_tick":actual,"seq":s,"pc_hex":row["pc_hex"],
                                "stage_revision":rev,"raw10":p["new_adc"+str(ch)]}
        l,q=(inputs[(ch,p["target_model_cycle"])] for ch in (0,2))
        need(l["actual_model_tick"]==q["actual_model_tick"] and l["seq"]+1==q["seq"],
             "PAUSE_PAIRED_MODELED_APPLY")
    return inputs,[{"source_line":line,**x} for line,x in resumes]

def join_adc(files,tape,term,inputs):
    planned={}
    for i,r in enumerate(F.lines(tape),1):
        t,k,ch,raw=r.split(";")
        if k=="ADC" and int(ch) in (0,2):
            planned[(int(ch),int(t))]={"requested_tick":int(t),"input_tape_line":i,"raw10":int(raw)}
    rows,hashes=A.native_rows(files,term["terminal_tick"])
    active={};pending=done=None;points={};counts={};clock=-1
    for seq,x in sorted(rows.items()):
        k=x["native_kind"];ch_field=x["address_hex"];t=x["cycles"];pc=x["pc_hex"];v=x["value_raw"]
        need(clock<=t,"PAUSE_ADC_CLOCK");clock=t
        if k=="A" and ch_field in ("0","2"):
            ch=int(ch_field);q=(ch,x["aux"])
            info=planned.get(q)
            need(info is not None and "apply" not in info and info["raw10"]==v,"PAUSE_ADC_UNEXPECTED_APPLY")
            if x["aux"]:
                w=inputs.get(q)
                need(w is not None and (w["seq"],w["raw10"],w["actual_model_tick"],w["pc_hex"])==(seq,v,t,pc),
                     "PAUSE_ADC_LEDGER_NATIVE_JOIN")
                info["enqueue_apply_ledger"]=w
            info["apply"]=x;active[ch]=q
        elif k=="S":
            need(pending is None and done is None,"PAUSE_ADC_OVERLAP_OR_UNREAD")
            ch=F.hexa(ch_field)&7
            if ch in (0,2):
                e=active.get(ch)
                need(e is not None and v==planned[e]["raw10"] and
                   (pc,ch_field)==(("da4e","8") if ch==0 else ("dabe","a")),"PAUSE_ADC_CHANNEL_SAMPLE")
                pending={"epoch":e,"sample":x}
        elif k=="B" and pending:
            need(ch_field=="2" and t-pending["sample"]["cycles"]==16 and "busy" not in pending,"PAUSE_ADC_BUSY")
            pending["busy"]=x
        elif k=="C" and pending:
            s=pending["sample"];ch=pending["epoch"][0]
            need(ch_field=="2" and "busy" in pending and v==((s["value_raw"]<<6)|ch)
                and t-s["cycles"] in (182,316),"PAUSE_ADC_COMPLETE")
            pending["complete"]=x;done,pending=pending,None
        elif k=="R" and ch_field=="3" and done:
            e=done["epoch"];s=done["sample"]
            need(pc==("dabb" if e[0]==0 else "dae4") and x["aux"]==0 and v==s["value_raw"]>>2 and
                 0<t-done["complete"]["cycles"]<=64,"PAUSE_ADC_RESULT_ROUTE")
            counts[e]=counts.get(e,0)+1
            if e not in points:points[e]={k:done[k] for k in ("sample","busy","complete")}|{"high_read":x}
            done=None
    need(set(planned)==set(points),"PAUSE_NO_COMPLETE_CHAIN_FOR_INPUT_EPOCH")
    return {f"adc{ch}":[{**d,"count":counts[k],"first":points[k]} for k,d in sorted(planned.items()) if k[0]==ch]
            for ch in (0,2)}, bool(done or pending)

def reconstruct(files,rom,mask):
    need(set(files)==C.MEMBERS,"PAUSE_CAPTURE_ROLE_SET")
    cfg,base=C.initial()
    need(files["fixed_profile.json"]==cfg and files["initial_tape.csv"]==base,"PAUSE_INITIAL_TAPE_REPLAY")
    need(sum(len(b) for k,b in files.items() if k.startswith("observed/"))<=F.NATIVE_MAX,"PAUSE_TOTAL_OBSERVER_LIMIT")
    static=E.native_static(rom);F.block(Path(mask),8192,F.MASK_SHA,8192)
    meta=F.parse(files["session.json"]);h=F.parse(files["command_history.json"])
    need(F.canonical(meta)==files["session.json"] and F.canonical(h)==files["command_history.json"] and not files["worker.stderr"],
         "PAUSE_TRANSCRIPT_CANONICAL_AND_CLEAN")
    states,pairs,adv=validate_history(meta,h)
    tape=C.effective_tape(base,pairs)
    need(files["effective_tape.csv"]==tape,"PAUSE_EFFECTIVE_TAPE_REPLAY")
    term=F.verify_summary(files,tape,C.HORIZON);n=F.audit_native(files,tape,term)
    need((term["steps"],term["terminal_tick"],term["observer_events"]) ==
         (states[-1]["steps"],states[-1]["cycle"],states[-1]["native_seq"]),"PAUSE_TERMINAL_NATIVE_MISMATCH")
    inputs,resumes=command_sources(files,states,pairs,adv)
    witnesses,tail=join_adc(files,tape,term,inputs)
    return {"schema":C.MANIFEST,"profile":C.PROFILE,**{k:meta[k] for k in (*C.IDS,"request_nonce","process")},
            "rom_sha256":F.ROM_SHA,"mask_sha256":F.MASK_SHA,"worker_sha256":C.WORKER,"worker_source_sha256":C.SOURCE,
            "observer_source_archive_sha256":C.ARCHIVE,"initial_tape_sha256":C.BASE_TAPE,"effective_tape_sha256":F.sha(tape),
            "terminal":term,"native_global":n,"pauses":states,"native_resume_boundaries":resumes,
            "adc_epochs":witnesses,"sample_pending_at_terminal_omitted":tail,"original_rom_program":static,
            "rom_comparison_scope":"GUEST ROM+MASK BYTE COMPARE; NO SECOND DEVICE OR FORCED CHECKSUM EXECUTION",
            "transport":"NONE","physical_measurement":False,"raw_units_only":True,"rpm_live_change":False,
            "session_control":"ONE LIVE CHILD; EXTERNAL ADC PAIR QUEUE ONLY; NO PHYSICAL ATOMICITY",
            "files":F.descriptor(files)}

def receipt(m,body,archive):
    return {"schema":C.RECEIPT,"profile":C.PROFILE,**{k:m[k] for k in (*C.IDS,"request_nonce","process")},
            "manifest_sha256":F.sha(body),"export_sha256":F.sha(archive)}

def verify(path,r,rom,mask):
    C.check_keys(r,RECEIPT_KEYS,"PAUSE_TRUSTED_RECEIPT_FIELDS");C.id_check(r);C.proc_check(r["process"])
    C.hex32(r["request_nonce"],"PAUSE_TRUSTED_NONCE")
    need(r["schema"]==C.RECEIPT and r["profile"]==C.PROFILE and
         all(type(r[k]) is str and re.fullmatch(F.SHA_RE,r[k]) for k in ("manifest_sha256","export_sha256")),
         "PAUSE_TRUSTED_RECEIPT")
    zdata=F.block(Path(path),F.EXPORT_MAX,r["export_sha256"])
    blocks={}
    with zipfile.ZipFile(io.BytesIO(zdata)) as z:
        names=z.namelist()
        need(len(names)==len(set(names)) and set(names)==C.MEMBERS|{"manifest.json"},"PAUSE_ZIP_ROLES")
        for x in z.infolist():
            need(not (x.flag_bits&1) and x.file_size<=F.FILE_MAX and not stat.S_ISLNK(x.external_attr>>16) and
                 x.compress_type in (zipfile.ZIP_STORED,zipfile.ZIP_DEFLATED),"PAUSE_ZIP_FILE_TYPE_LIMIT")
            blocks[x.filename]=z.read(x)
    man=blocks.pop("manifest.json");m=reconstruct(blocks,rom,mask)
    need(F.canonical(m)==man and receipt(m,man,zdata)==r,"PAUSE_TRUSTED_MANIFEST_REPLAY")
    return {"status":"VERIFIED_PAUSED_ARCHIVE_REOPENED","fresh_run":False,"receipt":r,"proof":m}

if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    for k in ("verify","trusted-receipt","rom","mask"):p.add_argument("--"+k,required=True,type=Path)
    r=p.parse_args()
    print(F.canonical(verify(r.verify,F.parse(F.block(r.trusted_receipt,16384)),r.rom,r.mask)).decode(),end="")

