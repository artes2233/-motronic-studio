#!/usr/bin/env python3
"""Probe the exact new M7 archive gate against independently reconstructed M6 source events."""
import argparse, io, json, re, runpy, zipfile
from collections import Counter
from pathlib import Path
from verify_pointer_group import CPU, LOADER, REC, NOMINAL, open_pinned, need, sha, verify_successor_records

BASE_SCOPE={"permitted_write":False,"current_or_live_state":False,"atomicity_proven":False,"free_sram_proven":False}
REL={"CC":"CURRENT_CURRENT","PP":"PREVIOUS_PREVIOUS","PC":"PREVIOUS_CURRENT"}
MIXED="BLOCK_MIXED_ORIGIN"
WAIT="BLOCK_INCOMPLETE_EPOCH"
READY="READY_OBSERVED_COHERENT"
UNKNOWN="UNKNOWN_EVIDENCE"
PHASE="UNKNOWN_PHASE"
PROFILE="B25_7951_CPU53_STOCK_WATCH"

def safety(x):
    return all(x.get(k) is v for k,v in BASE_SCOPE.items())

def frozen_release(path, zip_sha, code_sha, report_sha):
    raw=path.read_bytes()
    need(sha(raw)==zip_sha and 0<len(raw)<4*1024*1024,"M7 archive pin")
    with zipfile.ZipFile(io.BytesIO(raw)) as z:
        need(z.testzip() is None and len(set(z.namelist()))==len(z.namelist()),"M7 release CRC/roles")
        roots=tuple(n for n in z.namelist() if n.endswith("epoch_gate.py") and not n.endswith("test_epoch_gate.py"))
        need(len(roots)==1,"M7 one shipped gate")
        prefix=roots[0].removesuffix("epoch_gate.py")
        members={n.removeprefix(prefix):z.read(n) for n in z.namelist() if not n.endswith("/")}
        sums=next((members[n] for n in ("SHA256SUMS","SHA256SUMS.txt") if n in members),None)
        if sums is not None:
            lines=[re.split(r"\s+",ln,1) for ln in sums.decode("ascii").splitlines()]
            need(all(sha(members[n])==h for h,n in lines),"M7 release internal checksums")
        need(sha(members["epoch_gate.py"])==code_sha and sha(members["cpu53_epoch_report.json"])==report_sha,
             "M7 artifacts pinned separately")
        return members["epoch_gate.py"],json.loads(members["cpu53_epoch_report.json"]),len(members)

def main():
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument("workspace",type=Path)
    ap.add_argument("--code-sha",required=True)
    ap.add_argument("--report-sha",required=True)
    group=ap.add_mutually_exclusive_group(required=True)
    group.add_argument("--release-zip",type=Path)
    group.add_argument("--snapshot",type=Path)
    ap.add_argument("--release-sha")
    a=ap.parse_args()
    if a.release_zip:
        code,report,member_count=frozen_release(a.release_zip,a.release_sha,a.code_sha,a.report_sha)
    else:
        code=(a.snapshot/"epoch_gate.py").read_bytes()
        saved=(a.snapshot/"cpu53_epoch_report.json").read_bytes()
        need(sha(code)==a.code_sha and sha(saved)==a.report_sha,"M7 code and report pin")
        report=json.loads(saved);member_count=None
    # Load the independently checked candidate bytes in-process, not a VM or CLI child.
    import sys, types
    engine=types.ModuleType("_independent_m7_verified_module")
    sys.modules[engine.__name__]=engine
    exec(compile(code,"pinned_epoch_gate.py","exec"),engine.__dict__)
    scenario=a.workspace/"m6_sram_ownership_r1"/CPU[0]
    gate=engine.Cpu53Gate.open(scenario)
    with open_pinned(scenario.parent,CPU) as z:
        raw=z.read("boot/watch/ram_access.bin")
        start=z.read("boot/watch/ram_start.bin")
        end=z.read("boot/watch/ram_end.bin")
    groups, reads, _=verify_successor_records(raw,start,end)
    need(len(groups)==384 and len({r["pass"] for r in reads})==12 and len(reads)==30,"independent CPU53 scope")
    model_reads={r["record_high"]:r for r in reads}
    static_sequence={(pc,reg) for pc,reg,_ in LOADER}
    origins={}
    gen=0;progress=0
    verdicts=Counter();open_seen=[];complete_seen=[];mixed=[]
    challenged=[]
    # Iterate archived operations by original width. Expected write boundary comes from the actual loader
    # stream and the independently recomputed cursor, not from M7 report/query responses.
    stream=iter(enumerate(REC.iter_unpack(raw)))
    for idx,b in stream:
        t,st,pc,logical,reg,width,ph,irq,w,old,v=b
        reg_low=reg
        rowidx=idx
        if width==2:
            rowidx,hi=next(stream)
            need(rowidx==idx+1 and hi[:3]==b[:3] and hi[4]==reg+1 and hi[8]==w,"independent width-2 record pair")
        req=gate.request_for(rowidx)
        res=gate.assess(req)
        need(safety(res),"always no write/current/atomicity/free-SRAM at every operation")
        need((res["cursor"]["sequence"],res["cursor"]["cycle"],res["cursor"]["step"],res["cursor"]["pc_hex"])==
             (rowidx,t,st,f"{pc:04X}") and res["source"]["profile_id"]==PROFILE,
             "exact cursor/profile from binary")
        verdicts[res["status"]]+=1
        if w:
            if (pc,reg) in static_sequence:
                if progress==0:
                    gen+=1
                    need(groups[gen-1]["first_record"]==idx,"group independently opens here")
                origins[reg]=gen
                progress+=1
                if progress==8:
                    need(res["status"]==READY and res["group"]["pending_loader_stores"]==0 and
                         res["group"]["coherent_at_observed_cursor"] is True and
                         groups[gen-1]["last_record"]==idx and set(origins.values())=={gen},"close only on all 8 exact observed stores")
                    need(all(q["origin"]["epoch"]==gen and q["origin"]["relative"]=="CURRENT"
                             for q in res["group"]["register_bytes"]),"epoch origin for all bytes")
                    complete_seen.append(rowidx)
                    progress=0
                else:
                    need(res["status"]==WAIT and res["group"]["epoch"]==gen and
                         res["group"]["coherent_at_observed_cursor"] is False and
                         res["group"]["pending_loader_stores"]==8-progress,"refuse after any of first seven byte stores")
                    open_seen.append(rowidx)
            else:
                need(res["status"]==UNKNOWN and res["group"]["coherent_at_observed_cursor"] is False,
                     "non-loader observation cannot inherit archived coherence")
                origins={}
        elif rowidx in model_reads:
            x=model_reads[rowidx];rw=res["read_word"];g=res["group"]
            need(g["epoch"]==x["pass"] and g["state"]=="INCOMPLETE" and g["coherent_at_observed_cursor"] is False and
                 g["pending_loader_stores"]==x["group_byte_stores_pending"] and
                 rw["pointer_register_hex"]==x["reg"] and rw["byte_sequences_low_high"]==[x["record_low"],x["record_high"]] and
                 rw["raw_unsigned_u16"]==int(x["raw_word"],16)==NOMINAL[reg_low] and
                 rw["relation_low_high"]==REL[x["class_cp_low_high"]] and res["operation"]["scope_is_lifecycle_detection"] is False,
                 "read exact program origin/current group/RAW and not a phase transition")
            need([(o["epoch"],o["at"]["sequence"],o["at"]["cycle"],o["at"]["pc_hex"]) for o in rw["origins_low_high"]]==
                 [(x["low_pass"],x["low_record"],x["low_tick"],x["low_pc"]),
                  (x["high_pass"],x["high_record"],x["high_tick"],x["high_pc"])],"both original store locations")
            expected=MIXED if x["class_cp_low_high"]=="PC" else WAIT
            need(res["status"]==expected and rw["mixed_known_epoch"]==(expected==MIXED),"equal RAW can still be unpublishable")
            if expected==MIXED:mixed.append([rowidx,pc,t,rw["raw_unsigned_u16"],x["low_record"],x["high_record"]])
            challenged.append((rowidx,res["status"]))
    need(len(open_seen)==2688 and len(complete_seen)==384 and len(challenged)==30 and
         sum(verdicts.values())==55977 and len(mixed)==5,"boundary totals")
    need(json.loads(json.dumps(gate.report()))==report and safety(report),"persisted report equals exact replay, always no write")
    # A single prior READY exists in this archive; changing authority or cursor zeroes the evidence, not only writes.
    q=gate.request_for(complete_seen[137])
    checks=[]
    for label,delta,expected,reason in (
        ("shutdown lifecycle unsupported",{"evidence_phase":"SHUTDOWN"},PHASE,"REQUESTED_LIFECYCLE_PHASE_NOT_COVERED"),
        ("diagnostic lifecycle unsupported",{"evidence_phase":"ACTIVE_1"},PHASE,"REQUESTED_LIFECYCLE_PHASE_NOT_COVERED"),
        ("reset lifecycle unsupported",{"evidence_phase":"RESET"},PHASE,"REQUESTED_LIFECYCLE_PHASE_NOT_COVERED"),
        ("4400 numeric marker cannot establish epoch",{"4400":"FDE5"},UNKNOWN,"INVALID_QUERY_SCHEMA_OR_FIELDS"),
        ("B20 same map directory is not B25",{"profile_id":"B20_stock"},UNKNOWN,"QUERY_RUN_PROFILE_OR_ARCHIVE_DOES_NOT_MATCH"),
        ("different run same known source",{"run_id":"another-cpu53-run"},UNKNOWN,"QUERY_RUN_PROFILE_OR_ARCHIVE_DOES_NOT_MATCH"),
        ("incomplete word cursor (only low half)",{**gate.request_for(2362),"sequence":2361},UNKNOWN,"NO_FULL_OBSERVED_OPERATION_AT_SEQUENCE"),
        ("mixed ordinal with prior cycle",{"cycle":q["cycle"]-1},UNKNOWN,"STALE_OR_MIXED_CURSOR"),
        ("numeric-looking string ordinal",{"sequence":str(q["sequence"])},UNKNOWN,"INVALID_EXACT_CURSOR_TYPES"),
    ):
        result=gate.assess({**q,**delta})
        need(result["status"]==expected and result["reason"]==reason and safety(result)
             and result["group"] is None and result["cursor"] is None,label)
        checks.append({"case":label,"status":expected,"reason":reason})
    check=gate.assess(q)
    need(check["status"]==READY and safety(check), "only archived nonwrite observation")
    print(json.dumps({"scope":"PINNED CPU53 HOST ARCHIVE ONLY, no VM or hardware", "gate_sha256":a.code_sha,
       "report_sha256":a.report_sha,"release_zip_sha256":a.release_sha,"release_zip_entries":member_count,
       "complete_archived_8th_store_only":len(complete_seen),"incomplete_first_seven_store_cursors":len(open_seen),
       "original_byte_records":len(raw)//REC.size,"operation_safety_invariant_checked":sum(verdicts.values()),
       "operation_verdict_counts":verdicts,"entire_30_read_coverage":dict(Counter(s for _,s in challenged)),
       "with_relevant_observations_passes":len({r["pass"] for r in reads}),"observed_mixed_word_records":mixed,
       "nine_independent_query_refusals":checks,"archived_ready_is_never_write_permission":safety(check)},
       indent=2,sort_keys=True))
if __name__=="__main__": main()
