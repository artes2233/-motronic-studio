#!/usr/bin/env python3
"""Verify archived A and the one new UI-host B from detached receipt; never launch."""
import argparse, importlib, io, json, re, stat, sys, zipfile
from datetime import datetime
from pathlib import Path
from unittest.mock import patch
from f13a_oracle import *
from verify_f13a_qualification import WORKER, RECIPE, RECEIPT, pin, desc, exact_binding, verify_history
from verify_f13a_release import QUAL

PROFILE="B25_7951_F0FC_F13A_CALL132_READ_VIEW_VM_ONLY"
FRESH="FRESH_F13A_VM_LESSON"
ARCH="ARCHIVED_F13A_QUALIFICATION_CONTROL"
IDS=("job_id","run_id","launcher_nonce")
SCHEMA="motronic405-f13a-lesson-receipt.v1"
PROOF_KEYS={*IDS,"schema","mode","profile","recipe_id","request_nonce","manifest_sha256","export_sha256","graph_sha256"}
REQ={"schema":"motronic405-f13a-lesson-request.v1","recipe_id":RECIPE,"profile":PROFILE,
    "map_id":"F0FC","row_index":2,"column_index":6,"expected_old_raw":129,"new_raw":130}
FILES={"manifest.json","scenario.json","input_tape.csv","request.json","graph.json","worker.stdout",
       *("observed/"+n for n in REQUIRED)}
SERIES=["cell","q8","product","published44d4"]
HEXID={"job_id":r"f13ajob-[a-f0-9]{32}","run_id":r"f13arun-[a-f0-9]{32}","launcher_nonce":r"[a-f0-9]{48}"}
ARCHIVE_ID="libfile_fde3_f-0d07adae831481919cbf082cd3ad2555_95bc02ee52f081919164aa33f980b9a6"
def can(x):return (json.dumps(x,sort_keys=True,separators=(",",":"),ensure_ascii=True)+"\n").encode()
def ids(x):return {k:x[k] for k in IDS}
def roles(b):
    with zipfile.ZipFile(io.BytesIO(b)) as z:
        need(len(z.namelist())==len(FILES) and set(z.namelist())==FILES and
          sum(x.file_size for x in z.infolist())<5*1024*1024 and
          not any(stat.S_ISLNK(x.external_attr>>16) for x in z.infolist()) and z.testzip() is None,
          "exact sixteen capture ZIP members, no archived A blobs or guest ROM/mask")
        return {n:z.read(n) for n in FILES}

def bind(zbytes,external):
    need(isinstance(external,dict) and set(external)==PROOF_KEYS,"exact detached receipt object")
    need((external["schema"],external["mode"],external["profile"],external["recipe_id"])==(SCHEMA,FRESH,PROFILE,RECIPE) and
      all(re.fullmatch(p,external[k]) for k,p in HEXID.items()) and re.fullmatch(r"[a-f0-9]{32}",external["request_nonce"]),
      "detached closed recipe, typed IDs and request nonce")
    need(H(zbytes)==external["export_sha256"],"trusted external export SHA mismatch")
    c=roles(zbytes);man=read_json(c["manifest.json"]);g=read_json(c["graph.json"])
    need(H(c["manifest.json"])==external["manifest_sha256"] and H(c["graph.json"])==external["graph_sha256"] and
       c["manifest.json"]==can(man) and c["graph.json"]==can(g) and
       man["files"]=={n:desc(b) for n,b in c.items() if n!="manifest.json"} and
       ids(man)==ids(g)==ids(external),"exact source set and internal member roles bounded by external envelope")
    return c,man,g
def audited_point_sources(g,aa,bb,arec,external,X,Y):
    need(g["schema"]=="motronic405-f13a-lesson-graph.v1" and g["profile"]==PROFILE and g["recipe_id"]==RECIPE
       and g["plot_policy"]=="SEPARATE_RUN_LANES_NO_CROSS_JOIN" and g["time_basis"]=="MODEL_CYCLES" and ids(g)==ids(external)
       and g["series_keys"]==SERIES and len(g["lanes"])==2 and
       all(g[k] is False for k in ("physical_measurement","whole_state_rollback","guest_rom_changed")),
       "same B receipt, model cycles, separated two lanes")
    counts={}
    for i,(n,d,run) in enumerate(zip(g["lanes"],(aa,bb),(X,Y))):
        mode=FRESH if i else ARCH
        pre="observed/" if i else "capture/A/"
        counts[mode]={"main":0,"corroborating":0}
        need((n["role"],n["lane_id"],n["fresh_run"],n["record_count"],n["next_record_count"],n["terminal_tick"])==
           (mode,external["run_id"] if i else arec["run_id"],bool(i),1562,923,18470020)
           and set(n["series"])==set(SERIES) and all(len(v)==2 for v in n["series"].values())
           and len(n["markers"])==i*2,"typed lane ID cannot match another fresh B or stale control")
        if not i:
            need((n["qualification_library_id"],n["qualification_zip_sha256"],n["qualification_receipt_sha256"])==
                 (ARCHIVE_ID,QUAL,RECEIPT),"exact independent qualification used as archived control")
        def src(p,sub):
            source=p["source_member"]
            need(source.startswith(pre) and source[len(pre):] in d,"point belongs to the correct archive/current source directory")
            b=d[source[len(pre):]]
            j=p["source_line"]
            need(type(j) is int and 2<=j<=len(b.splitlines()) and p["source_sha256"]==H(b) and
              read_csv(b)[j-2]==p["native_row"],"exact independent member hash, physical line and native rows")
            counts[mode][sub]+=1
            return p["native_row"]
        def control(q,row,role,call,d2):
            need(q["units"]=="RAW" and q["source_role"]==mode and
               (q["role"],q["call_id"],q["axis_d2"],q["pc"],q["cycle"])==
               (role,call,d2,row["pc"].upper(),int(row["tick"])),
               "point exact computation site, cycle, call and axis/units")
        for j,p in enumerate(n["series"]["cell"]):
            row=src(p,"main");seq,t,step,pc=READS[j]
            control(p,row,"NATIVE_F13A_READ",132,97)
            need((int(row["seq"]),int(row["tick"]),int(row["step"]),row["pc"],row["cpu_addr"],row["kind"])==
                (seq,t,step,pc,"f13a","R") and
                (p["stock_raw"],p["effective_raw"],p["raw"],int(row["value_raw"]))==(129,129+i,129+i,129+i),
                "typed F13A raw markers distinguish stock/effective, not adjacent byte or wrong PC")
            if i:
                v=src(p["view_read_source"],"corroborating")
                need(digits(v,"source_access_seq","tick","step","call_id","stock_raw","effective_raw")== (seq,t,step,132,129,130)
                     and v["cpu_addr"]=="f13a" and v["requested_addr"]=="f13a" and v["pc"]==pc,
                     "effective graph bytes corroborate independent second native read ledger")
            else:need(p["view_read_source"] is None,"archived A no treatment")
        for field,pc,k,start,width,result_key,role in (
          ("q8","9a55","R",0x48,2,"q8","NATIVE_9A55_R48_Q8_8"),
          ("product","9a55","W",0x1c,4,"product_u32","NATIVE_9A55_PRODUCT_PAIR"),
          ("published44d4","9b9a","W",0x44d4,2,"ram44d4","NATIVE_9B9A_STORE_44D4"),
        ):
            for j,p in enumerate(n["series"][field]):
                row=src(p,"main");name="next_call_access.csv" if j else "native_access.csv"
                control(p,row,role,132+j,(97,12)[j])
                t=run["next_call" if j else "target"]
                rows=[src(v,"corroborating") for v in p["native_byte_sources"]]
                expected_tick=t["sink_tick" if field=="published44d4" else "mul_tick"]
                need(all(v["source_member"]==pre+name for v in [p,*p["native_byte_sources"]]) and len(rows)==width and
                   rows[0]==row and p["multi_byte_atomicity"]=="NOT_CLAIMED" and p["cycle"]==expected_tick and
                   [(HEX(x,"cpu_addr"),x["pc"],x["kind"],int(x["tick"])) for x in rows]==[(start+o,pc,k,expected_tick) for o in range(width)],
                   "resolved every role's ordered native constituent byte with its own evidence")
                need(p["raw"]==int.from_bytes(bytes(int(x["value_raw"]) for x in rows),"little")==t[result_key],
                    "plot value independently recovered from ordered native RAW bytes")
                if field=="published44d4":
                    prev=int.from_bytes(bytes(int(x["old_raw"]) for x in rows),"little")
                    need(p["previous_raw"]==prev and (not j or prev==run["target"]["ram44d4"]),
                         "the subsequent corresponding store carries differing prior A/B word")
        for j,p in enumerate(n["markers"]):
            row=src(p,"main");control(p,row,("APPLY_PRIVATE_DATA_READ_VIEW","RESTORE_PRIVATE_DATA_READ_VIEW")[j],132,97)
            need(row==run["view_events"][j] and p["raw"]==(130,129)[j] and p["cycle"]==(START,RESTORE)[j] and
               p["before_raw"]==(129,130)[j] and p["after_raw"]==p["raw"] and
               p["guest_rom_differences"]==p["guest_mask_differences"]==0 and p["effective_view_differences"]==1-j,
               "exact browser markers and point receipt; close before result, no byte write")
    need(sum(sum(q.values()) for q in counts.values())==52,"source join completeness")
    return counts

def verify(a):
    cap=pin(a.proof/"capture.zip",a.capture_sha,2*1024*1024)
    rec=read_json(pin(a.proof/"launcher_receipt.json",a.receipt_sha,8192))
    app=a.package.resolve(); modsrc=pin(app/"f13a_lesson.py",a.module_sha); html=pin(app/"START_RU.html",a.html_sha)
    pin(app/"serve.py",a.host_sha);need(html.count(b'id="lessonExperiment"')==1,"one UI selector")
    q=read_json(pin(a.qualification/"receipt.json",RECEIPT,8192));origA,origB=q["runs"]
    A={n:pin(a.qualification/"A"/n,d["sha256"],2097152) for n,d in origA["members"].items()}
    exact_binding(A,origA["members"]); assets=app/"f13a_material"
    expected_asset_roles={"qualification_receipt.json","qualified_native_checker.py","f13a_observer","input_tape.csv",
        *("archived_control/"+n for n in REQUIRED)}
    need((assets/"qualification_receipt.json").read_bytes()==(a.qualification/"receipt.json").read_bytes() and
       all((assets/"archived_control"/n).read_bytes()==b for n,b in A.items()) and
       {f.relative_to(assets).as_posix() for f in assets.rglob("*") if f.is_file()}==expected_asset_roles,
       "release installs only the exact archived A and source pins, no reusable B trace")
    c,m,g=bind(cap,rec);req=read_json(c["request.json"])
    need(set(req)==set(REQ)|{"request_nonce"} and all(type(req[k]) is type(v) and req[k]==v for k,v in REQ.items())
         and req["request_nonce"]==rec["request_nonce"] and H(c["request.json"])==m["request_sha256"]
         and read_json((a.proof/"exact_request.json").read_bytes())==req and m["request"]==req,
         "exact closed authorized recipe, same request nonce as captured UI request")
    answer=read_json((a.proof/"request_response.json").read_bytes());gr=read_json((a.proof/"graph_response.json").read_bytes())
    need({k:answer[k] for k in PROOF_KEYS}=={k:gr[k] for k in PROOF_KEYS}==rec and
         answer["manifest_canonical"].encode()==c["manifest.json"] and answer["manifest"]==m and
         gr["graph_canonical"].encode()==c["graph.json"]==(a.proof/"graph.json").read_bytes(),"actual receipt and graph response from UI capture")
    pins=m["pins"]
    need({k:pins[k] for k in ("rom_sha256","mask_sha256","worker_sha256","input_tape_sha256","qualification_zip_sha256",
        "qualification_receipt_sha256","launcher_module_sha256","historical_rpm_aba_base_zip_sha256")}==
        {"rom_sha256":ROM,"mask_sha256":MASK,"worker_sha256":WORKER,"input_tape_sha256":TAPE,
         "qualification_zip_sha256":QUAL,"qualification_receipt_sha256":RECEIPT,"launcher_module_sha256":H(modsrc),
         "historical_rpm_aba_base_zip_sha256":"4f220c4b0649b497b3d439e264df88e732ca1234f66cb83ecc411c43b49476f1"}
       and H(c["input_tape.csv"])==TAPE and pin(assets/"f13a_observer",WORKER) and
       c["input_tape.csv"]==pin(assets/"input_tape.csv",TAPE) and H(c["scenario.json"])==pins["scenario_sha256"],
       "exact independent worker, qualification source, original image and scenario/tape pins")
    sc=read_json(c["scenario.json"]);tape=[t.split(";") for t in c["input_tape.csv"].decode().splitlines()]
    need(sc["requested_model_tick"]==LIMIT and sc["input_tape_events"]==len(tape)==6014 and sc["uart_client"] is False and
         [{"tick":int(t),"raw":int(y)} for t,b,x,y in tape if (b,x)==("ADC","0")]==sc["adc0_raw_transitions"],
         "explicit exact sensor profile and phase-independent stimulus; not generalized controls")
    P=m["process"];start,end=(datetime.fromisoformat(P[k]) for k in ("start_utc","end_utc"))
    need(type(P["pid"]) is int and P["pid"]>0 and 0<P["elapsed_monotonic_ns"]<17*10**9 and P["exit"]==0 and
         datetime.fromisoformat(origB["finished_utc"])<start<end and
         rec["launcher_nonce"] not in {origA["launcher_nonce"],origB["launcher_nonce"]} and
         P["stdout_sha256"]==H(c["worker.stdout"]) and c["worker.stdout"]==c["observed/summary.txt"],
         "new B has new separately verified host launch record, not replayed qualification identities")
    need(m["schema"]=="motronic405-f13a-lesson-manifest.v1" and m["mode"]==FRESH and
       (m["profile"],m["recipe_id"],m["control_origin"])==(PROFILE,RECIPE,ARCH) and
       m["worker_executions"]==1 and m["fresh_run"] is True and m["physical_units"]=="UNKNOWN" and
       m["transport"]=="NONE" and m["original_files_verified_unchanged_after"] is True and
       m["treatment_kind"]=="ONE_FIXED_PRIVATE_DATA_READ_VIEW" and m["source_qualification_matched_by_hash_only"] is True and
       m["file_roles"]=={"archived_control_exported":False,"fresh_native_prefix":"observed/"} and
       all(m[k] is False for k in ("allowed_device_write","catalog_editable","guest_rom_changed","guest_mask_changed",
                                   "whole_state_rollback","physical_measurement","export_contains_rom")),
       "one recorded capped host B, archived A only, no guest writer or transport")
    B={n:c["observed/"+n] for n in REQUIRED}; exact_binding(B,origB["members"])
    oracle=stock_context(a.rom.read_bytes(),a.mask.read_bytes())
    X=compare_roles(A,oracle,False); Y=compare_roles(B,oracle,True);history=verify_history(A,B,X,Y)
    mp=m["evidence"]
    need(mp["fresh_B_target"]["q8_8"]==Y["target"]["q8"] and mp["fresh_B_target"]["normalized_raw_u32"]==Y["target"]["normalized_u32"]
         and mp["later_same_cell_reread_observed"] is False and mp["old_new_restored_effective_raw"]==[129,130,129] and
         mp["required_effective_reads"]==2 and mp["prior_44d4_history_delta"]==203 and m["terminal"]["input_tape_events_consumed"]==6014,
         "author summary checked against native B (never self-asserted proof)")
    sources=audited_point_sources(g,A,B,origA,rec,X,Y)
    refused={}
    def expect_reject(k,fn,why):
        try:fn()
        except ValueError as e:need(why in str(e),"unrelated rejection "+k);refused[k]=str(e)
        else:raise ValueError("negative accepted "+k)
    import copy
    gwrong=copy.deepcopy(g);gwrong["lanes"][1]["series"]["cell"][0]["source_line"]=571
    expect_reject("same substituted value of other native read promoted to first",lambda:audited_point_sources(gwrong,A,B,origA,rec,X,Y),"physical line")
    gwrong=copy.deepcopy(g);gwrong["lanes"][0]["fresh_run"]=True
    expect_reject("archived A called fresh",lambda:audited_point_sources(gwrong,A,B,origA,rec,X,Y),"typed lane ID")
    gwrong=copy.deepcopy(g);gwrong["lanes"][1]["series"]["published44d4"][1]["previous_raw"]=40549
    expect_reject("fabricated rollback in next graph detail",lambda:audited_point_sources(gwrong,A,B,origA,rec,X,Y),"differing prior")
    # Forge only local copies of evidence. External receipt is kept unchanged, not derived from changed files.
    f={**c}; f["observed/view_reads.csv"]=f["observed/view_reads.csv"].replace(b";129;130\n",b";129;131\n",1)
    fm={**m,"files":{n:desc(b) for n,b in f.items() if n!="manifest.json"}}; f["manifest.json"]=can(fm)
    b=io.BytesIO()
    with zipfile.ZipFile(b,"w",zipfile.ZIP_DEFLATED) as z:
        for n,x in sorted(f.items()):z.writestr(n,x)
    expect_reject("modified native value and rehashed inner manifest",lambda:bind(b.getvalue(),rec),"trusted external export SHA mismatch")
    sys.path.insert(0,str(app))
    mod=importlib.import_module("f13a_lesson")
    need(Path(mod.__file__).resolve()==app/"f13a_lesson.py","exact production reopen and validator")
    with patch("subprocess.Popen",side_effect=AssertionError("VM forbidden")),patch("socket.socket",side_effect=AssertionError("network forbidden")):
        v=mod.verify_bundle(a.proof/"capture.zip",rec,a.rom,a.mask,assets)
        need(v["status"]=="VERIFIED_HOST_F13A_LESSON_ARCHIVE_REOPENED" and v["new_run"] is v["fresh_run"] is False,"archive import never counted as new B")
        # Different receipt identity but identical source content remains unwelcome.
        expect_reject("new generated run ID plus old exact digest",lambda:mod.verify_bundle(a.proof/"capture.zip",
          {**rec,"run_id":"f13arun-"+"1"*32},a.rom,a.mask,assets),"F13A_NATIVE_GRAPH_RECONSTRUCTION")
    return {"native_B_capture_sha256":a.capture_sha,"detached_receipt_sha256":a.receipt_sha,"app_html_sha256":a.html_sha,
       "app_host_sha256":a.host_sha,"module_sha256":a.module_sha,"run_id":rec["run_id"],"archived_A_lane":origA["run_id"],
       "current_native_capture_member_hashes_checked":len(FILES),"additional_workers_by_audit":0,"observed_current_process":P,
       "runtime_terminal":m["terminal"],"separate_source_joins":sources,"qualified_A":X,"new_B":Y,"previous_state":history,
       "rejection_tests":refused,"archive_reopened":{"status":v["status"],"fresh_run":v["fresh_run"],"new_run":v["new_run"]},
       "physical_or_guest_writes":False,"graphical_browser_tested_by_auditor":False}

def main():
    p=argparse.ArgumentParser(description=__doc__)
    for k in ("proof","qualification","package","rom","mask"):p.add_argument("--"+k,type=Path,required=True)
    for k in ("capture-sha","receipt-sha","module-sha","host-sha","html-sha"):p.add_argument("--"+k,required=True)
    print(json.dumps(verify(p.parse_args()),indent=2,sort_keys=True))
if __name__=="__main__":main()
