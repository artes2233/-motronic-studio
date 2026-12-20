#!/usr/bin/env python3
"""Independent pause/stage/resume transcript check against actual native B25 model capture."""
import argparse,copy,io,json,re,stat,sys,zipfile,importlib
from pathlib import Path
from unittest.mock import patch
from native_adc_same_run import H,need,eligible_reads,native_csv
from pause_input_oracle import tape,transactions,check_clock,adc_pair,BASE,HORIZON,PAUSES,TARGET_TICKS
ROM="57302f5be00760fae50a1a4e033a19ba7206b0709201f44d5e21f086f4536822"
MASK="5923ed1baf97bf52dcd9b01f62e9414239412af846ad310ae63c539a473e61b8"
PROFILE="B25_7951_MANUAL_ADC0_ADC2_FIXED_TIMING_VM_ONLY"
IDS=("job_id","run_id","launcher_nonce")
PROC=("pid","parent_pid","kernel_start_ticks","exe_sha256")
ST=("status","revision","pid","horizon","cycle","steps","pc_hex","native_seq","pending","applied_pairs","raw0","raw2","sample_seen","fingerprint")
COMMIT=("target_model_cycle","expected_old_adc0","expected_old_adc2","new_adc0","new_adc2")
RECK=("schema","profile",*IDS,"request_nonce","process","manifest_sha256","export_sha256")
HK=("op","request","private_input_frame","private_output_frame","next_pause_nonce","elapsed_ns","process")
T=("cycle","steps","pc_hex","native_seq","applied_pairs","raw0","raw2","sample_seen","fingerprint","pid","horizon")
NATIVE=("adc_conversions.csv","adc_lifecycle.csv","adc_ram_access.csv","adc_result_reads.csv","bus_outputs.csv","diagnostics.csv",
        "engine_status.csv","exchange.csv","maps.csv","speed.csv","summary.txt","trace.csv",
        "live_inputs.csv","live_boundaries.csv","live_resume.csv")
ROLES={*("observed/"+n for n in NATIVE),"initial_tape.csv","effective_tape.csv","fixed_profile.json","session.json",
       "command_history.json","worker.stderr","manifest.json"}
INPUT=("event","revision","queued_tick","target_tick","actual_tick","channel","old_raw10","new_raw10","native_seq","pc_hex")
RESUME=("revision","from_step","from_cycle","from_pc_hex","from_native_seq","first_done_step","first_done_cycle","executed_pc_hex",
        "next_pc_hex","first_done_native_seq")
HEX32=r"[0-9a-f]{32}"
def matches(x,regex):return type(x) is str and re.fullmatch(regex,x) is not None
def subset(x,k):return {i:x[i] for i in k}
def canonical(x):return (json.dumps(x,sort_keys=True,separators=(",",":"),allow_nan=False)+"\n").encode("ascii")
def pin(p,expect,maximum):
    with p.open("rb") as f:b=f.read(maximum+1)
    need(0<len(b)<=maximum and H(b)==expect,"externally recorded exact bytes "+p.name)
    return b
def strict_json(b):
    def pairs(x):
        z=dict(x);need(len(z)==len(x),"duplicate JSON field");return z
    return json.loads(b,object_pairs_hook=pairs,parse_constant=lambda x:need(False,"nonfinite parsed JSON "+x))
def shape(r,ks,err):
    need(type(r) is dict and set(r)==set(ks),err)
def locked_ids(q):
    return (matches(q.get("job_id"),r"liveadcjob-[0-9a-f]{32}") and matches(q.get("run_id"),r"liveadcrun-[0-9a-f]{32}") and
            matches(q.get("launcher_nonce"),r"[0-9a-f]{48}"))
def objdesc(b):return {"bytes":len(b),"sha256":H(b)}
def native_of(p,name,header):return [r for _,r in native_csv(p["observed/"+name+".csv"],header)]

def session_proof(meta,hist,worker):
    shape(meta,("schema","profile",*IDS,"request_nonce","rom_sha256","mask_sha256","worker_sha256",
                "worker_source_sha256","initial_tape_sha256","process"),"exact live emitted session metadata")
    need(locked_ids(meta) and meta["schema"]=="motronic405-live-adc-session.v1" and meta["profile"]==PROFILE and
         matches(meta["request_nonce"],HEX32) and meta["rom_sha256"]==ROM and meta["mask_sha256"]==MASK and
         meta["worker_sha256"]==worker and meta["initial_tape_sha256"]==H(tape()[0]),"model profile process and immutable base tape")
    p=meta["process"];shape(p,PROC,"fixed externally observed process identity")
    need(all(type(p[k]) is int and p[k]>0 for k in PROC[:3]) and
         p["pid"]!=p["parent_pid"] and p["exe_sha256"]==worker,"host-held one process: PID, kernel start ticks and pinned executable")
    need(type(hist) is list and 8<=len(hist)<=21,"bounded transcript before decoding")
    current=None;tag=None;gate=set();all_t=[];states=[];staged=[];adv=[];actual_pauses=[];stopped=[];app_seq=[]
    for i,x in enumerate(hist):
        shape(x,HK,"exact command transcript role, no custom control data")
        need(x["process"]==p,"kernel process identity changed within run; cannot call it resume")
        ns=x["elapsed_ns"]
        need(type(ns) is int and 0<=ns<=120_000_000_000 and (i==0 or ns>all_t[-1]),"supervisor monotone elapsed clock")
        all_t.append(ns);raw=x["private_output_frame"]
        need(type(raw) is str and raw.isascii() and 0<len(raw)<2048 and raw.endswith("\n") and raw.count("\n")==1,
             "bounded single native reply frame")
        s=strict_json(raw);shape(s,ST,"complete native state cursor frame")
        need(all(type(s[j]) is int and s[j]>=0 for j in ("revision","pid","horizon","cycle","steps","native_seq","pending","applied_pairs","raw0","raw2","sample_seen")) and
             s["pid"]==p["pid"] and s["horizon"]==HORIZON and s["revision"]==i and s["pending"] in (0,1) and
             s["applied_pairs"] in (0,1,2) and s["sample_seen"]<=3 and matches(s["pc_hex"],r"[0-9a-f]{1,4}") and
             matches(s["fingerprint"],r"[0-9a-f]{16}"),"native authority, monotonic worker revision, exact modeled bounds")
        nxt=x["next_pause_nonce"]
        need(matches(nxt,HEX32) and nxt not in gate,"one fresh host revision nonce per transition")
        gate.add(nxt)
        cmd=x["request"];op=x["op"];frame=x["private_input_frame"]
        if not i:
            shape(cmd,("schema","profile","request_nonce"),"no arbitrary startup argv/input force")
            need(cmd=={"schema":"motronic405-live-adc-start.v1","profile":PROFILE,"request_nonce":meta["request_nonce"]} and
               op=="start" and frame is None and
               subset(s,("status","cycle","steps","pc_hex","native_seq","pending","applied_pairs","raw0","raw2","sample_seen"))==
               {"status":"READY","cycle":0,"steps":0,"pc_hex":"2080","native_seq":9,"pending":0,"applied_pairs":0,
                "raw0":BASE[0],"raw2":BASE[2],"sample_seen":0},"one initialized stock child and only starting input events")
            actual_pauses.append({**s,"step":s["steps"],"last_native_seq":s["native_seq"],"requested_checkpoint":0})
            app_seq.append("start")
        else:
            need(op in ("status","advance","stage","seal"),"closed manual control commands, no subprocess shell")
            keys={"status":(),"advance":("target_model_cycle",),"stage":COMMIT,"seal":()}[op]
            shape(cmd,(*IDS,"revision","pause_nonce",*keys),"no arbitrary address or control extras")
            need(subset(cmd,IDS)==subset(meta,IDS) and cmd["revision"]==i-1 and cmd["pause_nonce"]==tag,
                 "stale/foreign job or pause nonce attempted")
            name={"status":"OBS","advance":"ADVANCE","stage":"QUEUE","seal":"SEAL"}[op]
            args=list(cmd[k] for k in keys)
            need(all(type(z) is int for z in args) and frame==" ".join(map(str,(name,i,*args)))+"\n" and len(frame)<=112,
                 "typed host command and exactly bounded worker ASCII wire frame")
            ns_state={"status":"PAUSED","advance":"PAUSED","stage":"QUEUED","seal":"SEALED"}[op]
            need(s["status"]==ns_state,"same worker wire state machine")
            if op!="advance":
                need(subset(s,T)==subset(current,T),"paused worker executed or changed guest state during status/staging/seal")
                stopped.append({"revision":i,"op":op,"wall_gap_observed_ns":ns-all_t[i-1],"cycle":s["cycle"],
                  "held_fingerprint":s["fingerprint"]})
            if op=="stage":
                t,old0,old2,n0,n2=args
                need(current["pending"]==0 and s["pending"]==1 and s["cycle"]+1024<=t<=HORIZON-200000 and
                     t in TARGET_TICKS and (old0,old2)==(s["raw0"],s["raw2"]) and old0!=n0 and old2!=n2 and
                     256<=n0<=767 and 256<=n2<=767,"exact compare-and-stage of both external sensors without advancement")
                j=len(staged)
                need(j in (0,1) and t==TARGET_TICKS[j] and len(adv)==j+1 and
                     current["applied_pairs"]==j and (j==0 or current["sample_seen"]==3),"staged only at the appropriate distinct held phase")
                staged.append({"revision":i,"queue_cycle":s["cycle"],"queue_pc":s["pc_hex"],"queue_seq":s["native_seq"],
                               "target":t,"old":(old0,old2),"new":(n0,n2),"authorization_nonce":tag})
            elif op=="advance":
                k=len(adv);target=args[0]
                need(k<3 and target==(*PAUSES,HORIZON)[k] and target>current["cycle"] and
                   target<=s["cycle"]<=target+128 and s["steps"]>current["steps"] and
                   s["native_seq"]>current["native_seq"] and s["fingerprint"]!=current["fingerprint"],
                   "actual new instruction progress and changed native state, no restart or stale frame")
                if k:
                    q=staged[k-1]
                    need(current["pending"]==1 and s["applied_pairs"]==current["applied_pairs"]+1==k and
                         s["pending"]==0 and (s["raw0"],s["raw2"])==q["new"] and s["sample_seen"]==3,
                         "same still-running process reached queued ADC input and actually sampled it")
                else:need(s["pending"]==s["applied_pairs"]==s["sample_seen"]==0 and (s["raw0"],s["raw2"])==(433,349),
                     "nothing staged or applied in startup prefix")
                actual_pauses.append({**s,"step":s["steps"],"last_native_seq":s["native_seq"],"requested_checkpoint":target})
                adv.append((i,current,s))
            elif op=="seal":
                need(i==len(hist)-1 and len(adv)==3 and len(staged)==2 and s["pending"]==0 and
                     s["cycle"]>=HORIZON and s["applied_pairs"]==2 and s["sample_seen"]==3 and (s["raw0"],s["raw2"])==(433,349),
                     "seal final same already-completed process, no artifactual resume or open staging")
            else:need(s["pending"]==current["pending"],"status must not stage or apply any input")
            if op!="status":app_seq.append(op)
        states.append(s);current=s;tag=nxt
    need(app_seq==["start","advance","stage","advance","stage","advance","seal"] and
         any(x["op"]=="status" and x["cycle"]>=PAUSES[0] and x["wall_gap_observed_ns"]>=20_000_000 for x in stopped),
         "documented observed pause interval with state held, not merely two adjacent render calls")
    check_clock(actual_pauses)
    return states,adv,staged,stopped

def witnessed_rows(payload,raw):
    states,adv,pairs,_=raw
    b=native_of(payload,"live_boundaries",tuple(k for k in ST if k!="horizon"))
    need(len(b)==len(states) and all(x=={k:str(s[k]) for k in x} for x,s in zip(b,states)),
         "actual worker pause/status/stage/seal CSV agrees with captured private output frames")
    rr=native_of(payload,"live_resume",RESUME)
    need(len(rr)==len(adv)==3,"three captured continuation first native instructions")
    detail=[]
    for i,(w,(rev,before,end)) in enumerate(zip(rr,adv),2):
        need((int(w["revision"]),int(w["from_step"]),int(w["from_cycle"]),w["from_pc_hex"],int(w["from_native_seq"]))==
             (rev,before["steps"],before["cycle"],before["pc_hex"],before["native_seq"]) and
             int(w["first_done_step"])==before["steps"]+1<=end["steps"] and
             before["cycle"]<int(w["first_done_cycle"])<=end["cycle"] and
             before["native_seq"]<=int(w["first_done_native_seq"])<=end["native_seq"] and
             all(matches(w[n],r"[0-9a-f]{1,4}") for n in ("executed_pc_hex","next_pc_hex")),
             "first real resumed instruction joins exact preceding paused opcode cursor without restarting")
        detail.append({"source_line":i,**w})
    ll=native_of(payload,"live_inputs",INPUT)
    need(len(ll)==8,"two exactly paired queued/applied accepted transactions")
    seen={}
    for i,q in enumerate(pairs):
        cc=ll[4*i:4*i+4]
        applied=[]
        for j,r in enumerate(cc):
            n=j%2;key=("QUEUED" if j<2 else "APPLIED")
            need(r["event"]==key and tuple(int(r[k]) for k in ("revision","queued_tick","target_tick","channel","old_raw10","new_raw10"))==
               (q["revision"],q["queue_cycle"],q["target"],n*2,q["old"][n],q["new"][n]),
               "private staged exact pair matches native input ledger and cannot change other channels")
            a,s=int(r["actual_tick"]),int(r["native_seq"])
            if j<2:need((a,s,r["pc_hex"])==(q["queue_cycle"],0,q["queue_pc"]),"queue row not a native application")
            else:
                need(q["target"]<=a<=q["target"]+1024 and q["queue_seq"]<s and matches(r["pc_hex"],r"[0-9a-f]{1,4}"),
                     "future pair actually applied after matching pause and before modeled ADC sample")
                applied.append((a,s,r["pc_hex"]))
                seen[(n*2,q["target"])]=(4*i+2+j,a,s,r["pc_hex"],q["new"][n])
        need(applied[0][0]==applied[1][0] and applied[0][1]+1==applied[1][1] and applied[0][2]==applied[1][2],
             "both ADC input applies co-occur at one simulated execution boundary, not physical atomicity")
    return seen,detail

def check_adc_join(trace,actual):
    for ch in (0,2):
        for stage in trace["per_channel_proven_epochs"][str(ch)][1:]:
            req=stage["input"]["tick"];a=stage["applied"];p=stage["proof"]
            _,t,s,pc,rv=actual[(ch,req)]
            need((a["cycle"],a["seq"],a["pc"],a["value"])==(t,s,pc,rv) and
                 a["seq"]<p["sample"]["seq"]<p["busy"]["seq"]<p["complete"]["seq"]<p["observed_consumer"]["seq"],
                 "same epoch future application bytes directly joined to correctly completed native ADC result")

def bind(zb,rec):
    shape(rec,RECK,"closed independent receipt")
    need(locked_ids(rec) and rec["schema"]=="motronic405-live-adc-receipt.v1" and rec["profile"]==PROFILE and
         matches(rec["request_nonce"],HEX32) and H(zb)==rec["export_sha256"],"external detached full export SHA or session invalid")
    with zipfile.ZipFile(io.BytesIO(zb)) as z:
        n=z.namelist()
        need(set(n)==ROLES and len(n)==len(ROLES) and z.testzip() is None and
             sum(i.file_size for i in z.infolist())<=25*1024*1024 and not any(stat.S_ISLNK(i.external_attr>>16) for i in z.infolist()),
             "complete paused evidence packet, no extra guest/archival blobs")
        cap={i:z.read(i) for i in n}
    m=strict_json(cap["manifest.json"]);meta=strict_json(cap["session.json"])
    need(H(cap["manifest.json"])==rec["manifest_sha256"] and m["files"]=={i:objdesc(b) for i,b in cap.items() if i!="manifest.json"} and
         subset(m,(*IDS,"request_nonce","process"))==subset(meta,(*IDS,"request_nonce","process"))==subset(rec,(*IDS,"request_nonce","process")),
         "every payload source externally bound to same uninterrupted session")
    return cap,m,meta

def verify(a):
    p=a.proof
    z=pin(p/"capture.zip",a.capture_sha,16*1024*1024)
    rec=strict_json(pin(p/"launcher_receipt.json",a.receipt_sha,8192))
    data,m,meta=bind(z,rec)
    root=a.package.resolve()
    pin(root/"paused_worker",a.worker_sha,4*1024*1024);pin(a.rom,ROM,32768);pin(a.mask,MASK,8192)
    hist=strict_json(data["command_history.json"]);s=session_proof(meta,hist,a.worker_sha)
    act,bound=witnessed_rows(data,s)
    q1,q2=s[2];a0,a2=q1["new"]
    stage=transactions(a0,a2)
    initial,i_result=tape();effective,e_result=tape(stage)
    need(data["initial_tape.csv"]==initial and data["effective_tape.csv"]==effective and q2["new"]==(433,349) and
         m["initial_tape_sha256"]==H(initial) and m["effective_tape_sha256"]==H(effective) and m["transport"]=="NONE" and
         m["physical_measurement"] is False and m["rpm_live_change"] is False and m["raw_units_only"] is True and
         m["schema"]=="motronic405-live-adc-manifest.v1" and m["worker_sha256"]==a.worker_sha and
         m["worker_source_sha256"]==meta["worker_source_sha256"] and not data["worker.stderr"],"exact original initial-only and subsequently effective staged tapes")
    # Separate trusted supervisor observations from the journal/enclosed worker self-report.
    proc=strict_json((p/"external_proc.json").read_bytes())
    summary_external=strict_json((p/"test_summary.json").read_bytes())
    need(summary_external["status"]=="PASS" and summary_external["positive_worker_starts"]==1 and
         summary_external["actual_localhost"] is True and summary_external["graphical_browser"] is False and
         summary_external["external_pid_snapshots"]==len(proc)==9 and summary_external["external_pidfd_exited_after_seal"] is True and
         summary_external["receipt"]==rec,"positive actual loopback and separately observed process/pidfd termination")
    expected_roles=["stock-paused-observer","stock-b25-rom","stock-b25-mask","initial_tape.csv","observed",str(HORIZON)]
    for i,w in enumerate(proc):
        boundary_state=s[0][i]
        need(w["process"]==meta["process"] and w["pidfd_alive"] is True and w["argv_roles"]==expected_roles and
             w["proc_state"]!="Z" and subset(w,("revision","cycle","steps","native_seq"))==subset(boundary_state,("revision","cycle","steps","native_seq")) and
             w["snapshot"]==boundary_state["fingerprint"],"external process tag does not match each emitted native boundary")
    choice=strict_json((p/"actual_postpause_choice.json").read_bytes())
    q=s[2][0];nonce=q["authorization_nonce"]
    seed=choice["rng_witness_128bit"]
    need(matches(seed,HEX32) and choice["pause_nonce"]==nonce and
         choice["observed_cycle_before_choice"]==q["queue_cycle"] and choice["received_native_seq_before_choice"]==q["queue_seq"] and
         choice["delay_seconds_at_least"]==0.085,"nonce challenge chosen after exact observed hold, not startup raw replay")
    digest=bytes.fromhex(H((nonce+seed).encode("ascii")));n0=680+(digest[0]%72);n2=560+(digest[1]%66)
    if n0==687:n0=688
    need((n0,n2)==(choice["generated_adc0"],choice["generated_adc2"])==q["new"],
         "actual post-pause challenge reproduces only staged ADC pair")
    # The observed HTTP response envelopes share job identity and exact sealed native receipt.
    actual_seal=strict_json((p/"actual_seal_response.json").read_bytes())
    calls=strict_json((p/"actual_http_transcript.json").read_bytes());pos=[x for x in calls if x["status"]==200]
    need(actual_seal["receipt"]==rec and actual_seal["manifest"]==m and
         actual_seal["manifest_canonical"].encode()==data["manifest.json"] and
         [x["op"] for x in pos]==[u["op"] for u in hist]+["export"] and
         len([x for x in calls if x["status"]!=200])>=10,
         "actual HTTP session reports one start, same active commands and sealed result")
    for i,(call,worker_row) in enumerate(zip(pos,hist)):
        w=call["response"]
        need(call["request"]==worker_row["request"] and subset(w,IDS)==subset(rec,IDS) and
             w["process"]==rec["process"] and w["pause_nonce"]==worker_row["next_pause_nonce"] and w["state"]==s[0][i],
             "native/control data bound to corresponding captured loopback response")
    need(pos[-1]["binary_sha256"]==rec["export_sha256"] and pos[-1]["bytes"]==len(z),
         "actual exported sealed ZIP same independent SHA")
    lim=m["terminal"];last=s[0][-1]
    term=dict(x.split("=",1) for x in data["observed/summary.txt"].decode("ascii").split())
    need(lim["input_events_consumed"]==lim["input_tape_rows"]==2064 and lim["steps"]==last["steps"] and
         lim["terminal_tick"]==last["cycle"] and lim["observer_events"]==last["native_seq"] and
         lim["requested_horizon"]==HORIZON and int(term["model_cycles"])==lim["terminal_tick"] and
         int(term["steps"])==lim["steps"] and term["events"]=="2064/2064" and term["offline_no_uart_client"]=="1" and
         term["ROM_check"]=="PASS" and all(term[k]=="0" for k in ("resets","watchdog","HSI_lost","HSO_overwrite","overruns","collisions")),
         "same finished process's native summary and separately counted ADC records")
    v,_=eligible_reads(data,effective,lim,minimum_epochs=3)
    adc_pair(v,a0,a2);check_adc_join(v,act)
    denies={}
    def reject(name,fn,why):
        try:fn()
        except ValueError as exc:
            need(why in str(exc),"unrelated mutation refusal "+name+": "+str(exc));denies[name]=str(exc)
        else:raise ValueError("unexpected negative accepted "+name)
    broken=copy.deepcopy(hist);broken[2]["process"]["kernel_start_ticks"]+=1
    reject("same PID different birth epoch",lambda:session_proof(meta,broken,a.worker_sha),"kernel process identity changed")
    broken=copy.deepcopy(hist);stage_index=next(i for i,x in enumerate(broken) if x["op"]=="stage")
    broken[stage_index]["request"]["pause_nonce"]="8"*32
    reject("old/foreign pause nonce attached to otherwise valid pair",lambda:session_proof(meta,broken,a.worker_sha),"stale/foreign")
    broken=copy.deepcopy(hist);e=strict_json(broken[stage_index]["private_output_frame"])
    e["cycle"]+=2;broken[stage_index]["private_output_frame"]=canonical(e).decode()
    reject("movement while staging disguised as same PID",lambda:session_proof(meta,broken,a.worker_sha),"paused worker executed")
    bad={**data};sline=bad["observed/live_resume.csv"].decode().splitlines();sp=sline[2].split(";");sp[5]=str(int(sp[5])+1)
    sline[2]=";".join(sp);bad["observed/live_resume.csv"]=("\n".join(sline)+"\n").encode()
    reject("skip first instruction and label moved cursor resume",lambda:witnessed_rows(bad,s),"first real resumed instruction")
    bad={**data};sline=bad["observed/live_inputs.csv"].decode().splitlines();sp=sline[4].split(";");sp[4]=str(int(sp[4])+1)
    sline[4]=";".join(sp);bad["observed/live_inputs.csv"]=("\n".join(sline)+"\n").encode()
    reject("split pair into two model cycles though raw results look right",lambda:witnessed_rows(bad,s),"one simulated execution boundary")
    man={**m,"files":{n:objdesc(u) for n,u in bad.items() if n!="manifest.json"}}
    bad["manifest.json"]=canonical(man)
    f=io.BytesIO()
    with zipfile.ZipFile(f,"w",zipfile.ZIP_DEFLATED) as zipf:
        for n,u in bad.items():zipf.writestr(n,u)
    reject("forged ledger and recomputed member SHA but unchanged trusted receipt",lambda:bind(f.getvalue(),rec),"external detached full export")
    sys.path.insert(0,str(root));ver=importlib.import_module("paused_proof")
    need(Path(ver.__file__).resolve()==root/"paused_proof.py","actual shipped reopen code")
    with patch("subprocess.Popen",side_effect=AssertionError("no worker")),patch("socket.socket",side_effect=AssertionError("no socket")):
        r=ver.verify(p/"capture.zip",rec,a.rom,a.mask)
        need(r["status"]=="VERIFIED_PAUSED_ARCHIVE_REOPENED" and r["fresh_run"] is False,
             "opening stored receipt is archive-only, cannot claim actual new live session")
    return {"detached_receipt_sha256":a.receipt_sha,"native_capture_sha256":a.capture_sha,"worker_sha256":a.worker_sha,
            "actual_launcher_id":subset(meta,IDS),"same_observed_child_process":meta["process"],"external_proc_observations":len(proc),
            "verified_loopback_command_denials":len([x for x in calls if x["status"]!=200]),"native_postpause_nonce_pair":choice,
            "input_unmodified_before_stage":i_result,
            "effective_reconstructed_tape":e_result,"native_first_resumed_steps":bound,"observed_pause_ack_idle_states":s[3],
            "actual_command_sealed_frames":len(hist),"native_stage_and_apply_pairs":s[2],
            "native_observer":v,"native_terminal":lim,"CRC_and_SHA_member_count":len(ROLES),
            "negative_tests":denies,"bounded_same_process_model_only":True,"external_transport":False,"physical_measurement":False,
            "archive_open_production_fresh":r["fresh_run"],"no_VM_start_by_auditor":0}

def main():
    p=argparse.ArgumentParser(description=__doc__)
    for k in ("proof","package","rom","mask"):p.add_argument("--"+k,type=Path,required=True)
    for k in ("capture-sha","receipt-sha","worker-sha"):p.add_argument("--"+k,required=True)
    print(json.dumps(verify(p.parse_args()),indent=2,sort_keys=True))
if __name__=="__main__":main()
