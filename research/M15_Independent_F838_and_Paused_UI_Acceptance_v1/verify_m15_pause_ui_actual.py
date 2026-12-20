#!/usr/bin/env python3
"""Offline exact M15 installed UI and M15 paused same-running-VM evidence audit."""
import argparse,copy,importlib,io,json,re,sys,zipfile,stat
from email.message import Message
from pathlib import Path
from collections import Counter
from types import SimpleNamespace
from unittest.mock import patch
import verify_pause_actual as Q
from native_adc_same_run import H,need,eligible_reads,tape_rows
from pause_input_oracle import tape,adc_pair,HORIZON

PAUSES=(1381007,2891773)
TARGETS=(1917203,3111207)
BASE0=(433,349)
WORKER="db7896492b7f4e5bfc1406010757b331cf8a4181e8b28330407b36f51babed29"
ROM=Q.ROM
MASK=Q.MASK
OLD_HTML="467e226de83f4ae07c9347dd0a59bea53fce3d25db6ab2feeb7d0e2549db8830"
OLD_HOST="9a5ba3f9e09f2f4db65337eb037fac4b771ed6b3b8b6af05ebd913f0242e72e6"
M14_RUN="liveadcrun-a69617c3e1c3e8727240c1652e1f1fc6"
M14_BASE="eb0aaef85198e4921c34fd968437f1a7d06859d53ca20b5dfaa1fb42735e7e00"
CHECKPOINT="bfb0558f244c094f47da8044b51724929b9351ac42c4cf6d7603024a35170621"
M14_ROLES={"paused_worker":WORKER,"paused_contract.py":"daadde178b094a044cdbba316648fb8f27d91b7b41a55a2b25d8759febfe3195",
 "paused_proof.py":"31b88a08844783d17fea8097c56e8e1f48588a59e80bb608f074c919e44ae941",
 "paused_runtime.py":"4ed9d1a4e4c37722da7d31280a57334eb783fcaf8541984fc8b1b6eae76bda7c"}
PACKAGING_ONLY={"LAUNCH_RU.md":"cee1ae294493499a674cc2286d4dde7039975d82a3bb625d4c8dde2aeb9a8cb1",
 "README_RU.md":"6ada9b2abc0aa784b3f2079cfabf9186f29233cc8556d14a0c4c0cf4187f9510",
 "package_release.py":"5a181c1bef0ec03d105bc99dc24a01c115cc35d5fb72d11eb80803bd650acc07"}
VERIFY=Q.strict_json
IDS=Q.IDS
def read_sha_lines(p):
    a={}
    for line in p.read_text().splitlines():
        h,n=line.split("  ",1)
        need(re.fullmatch(r"[0-9a-f]{64}",h) and n not in a and not Path(n).is_absolute() and ".." not in Path(n).parts,"exact app SHA file list")
        a[n]=h
    root=p.parent
    need(all(H((root/k).read_bytes())==h for k,h in a.items()),"installed app hash list")
    return a

def static_application(args):
    old=args.m14.resolve();root=args.app.resolve()
    hm={**M14_ROLES,"START_RU.html":args.html_sha,"serve.py":args.host_sha}
    now={n:Q.pin(root/n,h,5*1024*1024) for n,h in hm.items()}
    prevhtml=Q.pin(old/"START_RU.html",OLD_HTML,5*1024*1024)
    prevhost=Q.pin(old/"serve.py",OLD_HOST,64*1024)
    oldi=read_sha_lines(old/"SHA256SUMS.txt")
    newi=read_sha_lines(root/"SHA256SUMS.txt")
    prior_updates={n for n,h in oldi.items() if newi.get(n)!=h}
    runtime_updates={"START_RU.html","serve.py"}
    ancillary=prior_updates-runtime_updates
    need(set(oldi)<=set(newi) and runtime_updates<=prior_updates and
         (not ancillary or {n:newi[n] for n in ancillary}==PACKAGING_ONLY) and
         all((old/n).read_bytes()==(root/n).read_bytes() for n in set(oldi)-prior_updates),
         "all prior app files preserved except audited UI/host and exact release documentation/packager")
    js=lambda h:re.findall(r"<script(?:\s[^>]*)?>(.*?)</script>",h.decode("utf-8"),re.S)
    src=now["START_RU.html"];A,B=js(prevhtml),js(src)
    need(len(A)==len(B)==9 and [i for i in range(9) if A[i]!=B[i]]==[3,8] and
         src.count(b'id="pausedPanel"')==1 and src.count(b'value="M405_PAUSED_UI_DISABLED"')==1 and
         src.count(b'value="M405_PAUSED_UI_ENABLED"')==0 and
         (root/"paused_ui.js").read_text() in B[3],"existing one HTML shell, trusted opt-in marker and tightly scoped script diff")
    needle="        page=page.replace('NAME_LOCAL_TOKEN_VALUE',self.server.token)"
    fix="        if self.server.paused_lab is not None:\n            page=page.replace('M405_PAUSED_UI_DISABLED','M405_PAUSED_UI_ENABLED',1)\n"
    need(prevhost.decode().count(needle)==1 and now["serve.py"]==
         prevhost.decode().replace(OLD_HTML,args.html_sha,1).replace(needle,fix+needle,1).encode(),
         "only launcher HTML pin and opt-in marker changed, paused and legacy runtime exact")
    sys.path.insert(0,str(root))
    token="t"*43
    expect_port="127.0.0.1:8765"
    with patch("subprocess.Popen",side_effect=AssertionError("no process")),patch("socket.socket",side_effect=AssertionError("no socket")):
        M=importlib.import_module("serve");need(Path(M.__file__).resolve()==root/"serve.py","test exact shipped handler")
        def fake(enabled,host=expect_port):
            x=M.Handler.__new__(M.Handler);x.headers=Message();x.headers["Host"]=host;x.path="/"
            x.server=SimpleNamespace(host=expect_port,token=token,page=src.decode(),paused_lab=object() if enabled else None)
            x.client_address=("127.0.0.1",12345)
            response=[]
            x.send_data=lambda s,d,m,c:response.append((s,d,m,c));x.fail=lambda s,e:response.append((s,e))
            return x,response
        for value in (False,True):
            p,h=fake(value)
            p.do_GET();need(len(h)==1 and h[0][0]==200,"actual assembled app loopback handler GET")
            _,raw,m,c=h[0];s=raw.decode()
            need(f'value="M405_PAUSED_UI_{"ENABLED" if value else "DISABLED"}"' in s and
                 f'<meta name="m405-local-token" content="{token}">' in s and
                 "'none'" in c and "connect-src 'self'" in c and "frame-ancestors 'none'" in c and "script-src 'nonce-" in c,
                 "GET exact optional live marker, bound token and same-origin CSP")
        p,h=fake(False);p.path="/api/mvp03/live-adc/start"
        p.do_POST();need(len(h)==1 and h[0][0]==404,"optional endpoint disabled by host, not UI alone")
        p,h=fake(True,"other.invalid");p.do_GET();need(len(h)==1 and h[0][0]==403,"no nonloopback acceptance")
    result={"shipped_pins":hm,"old_payload_files_exact_other_than_html_host":len(oldi)-len(prior_updates),"regenerated_payload_files":len(newi),
            "default_off_host_code":True,"one_same_origin_server":True,"same_M14_worker_contract_runtime":True,
            "actual_handler_GET_CSP_gate":True,"runtime_worker_not_executed":True}
    if ancillary:result["also_updated_for_packaging_not_runtime"]=sorted(ancillary)
    return result

def effective(b0,b2):
    orig,br=tape()
    v=[tuple(x.split(";")) for x in orig.decode("ascii").splitlines()]
    new={(str(TARGETS[0]),"ADC","0",str(b0)),(str(TARGETS[0]),"ADC","2",str(b2)),
         (str(TARGETS[1]),"ADC","0","433"),(str(TARGETS[1]),"ADC","2","349")}
    need(all(int(a[0]) not in set(TARGETS) for a in v),"new independent future times do not tie startup role")
    out=v[:10]+sorted(v[10:]+list(new),key=lambda x:(int(x[0]),x[1],int(x[2]),x[3]))
    b="".join(";".join(x)+"\n" for x in out).encode("ascii")
    need(br["expected_tape_rows"]==2060 and H(orig)==M14_BASE and len(out)==2064 and len(new)==4,
         "exact initial tape and only four causal future inputs")
    return orig,b
def pause_clock(rows):
    need(tuple(int(x["requested_checkpoint"]) for x in rows)==(0,*PAUSES,HORIZON) and
         all(int(x["requested_checkpoint"])<=int(x["cycle"])<=int(x["requested_checkpoint"])+128 for x in rows) and
         all(a["steps"]<b["steps"] and a["native_seq"]<b["native_seq"] for a,b in zip(rows,rows[1:])),
         "continuously advancing instruction, observer and model clocks at the three exact requests")
def wire(meta,hist):
    with patch.object(Q,"PAUSES",PAUSES),patch.object(Q,"TARGET_TICKS",TARGETS),patch.object(Q,"check_clock",pause_clock):
        return Q.session_proof(meta,hist,WORKER)
def row_record(src):
    fix={"address_hex":format(src["address"],"x"),"aux":src["aux"],"cycles":src["cycle"],"native_kind":src["kind"],
        "pc_hex":src["pc"],"seq":src["seq"],"source_line":src["source_line"],"source_member":src["source_member"],
        "source_member_sha256":src["source_sha256"],"value_raw":src["value"]}
    return fix
def prove_points(manifest,e,ledger,stages):
    view={}
    revs={q["target"]:q["revision"] for q in stages}
    for ch in (0,2):
        d=[]
        for independent,pt in zip(e["per_channel_proven_epochs"][str(ch)],manifest["adc_epochs"][f"adc{ch}"]):
            t=independent["input"]["tick"];raw=independent["input"]["value"];raw_proof=independent["proof"]
            need(pt["requested_tick"]==t and pt["raw10"]==raw and
                 pt["input_tape_line"]==independent["input"]["input_tape_line"] and pt["count"]==independent["read_count"] and
                 pt["apply"]==row_record(independent["applied"]) and
                 pt["first"]=={k:row_record(raw_proof[r]) for k,r in (("sample","sample"),("busy","busy"),("complete","complete"),("high_read","observed_consumer"))},
                 "each UI sealed point equals actual per-channel source row, not a semantically plausible scalar")
            if t:
                l,tick,ss,pc,reg=ledger[(ch,t)]
                row=pt["enqueue_apply_ledger"]
                need(row=={"ledger_line":l,"actual_model_tick":tick,"seq":ss,"pc_hex":pc,
                           "raw10":reg,"stage_revision":revs[t]},
                     "actual source pair joined to its own queue revision")
            else:need("enqueue_apply_ledger" not in pt,"startup input is not post-pause edit")
            d.append({"raw10":raw,"high":pt["first"]["high_read"]["value_raw"],"request_tick":t,
                      "apply":pt["apply"],"sample":pt["first"]["sample"],"read":pt["first"]["high_read"]})
        need(len(manifest["adc_epochs"][f"adc{ch}"])==len(d)==3,"exact three model epochs, no forged or omitted chart point")
        view[str(ch)]=d
    return view

def checkpoint(a):
    raw=Q.pin(a.checkpoint,CHECKPOINT,512*1024)
    with zipfile.ZipFile(io.BytesIO(raw)) as z:
        roles={"actual_http_transcript.json","actual_postpause_choice.json","actual_ready.json","actual_seal_response.json",
            "capture.zip","checkpoint_application_pins.json","external_proc.json","external_proc_exit.json","launcher_receipt.json",
            "test_summary.json","visible_current_source.json"}
        need(len(z.namelist())==len(set(z.namelist()))==12 and set(z.namelist())==roles|{"SHA256SUMS.txt"} and
             not any(stat.S_ISLNK(o.external_attr>>16) for o in z.infolist()) and
             sum(o.file_size for o in z.infolist())<=2*1024*1024 and z.testzip() is None,"bounded exact durable checkpoint")
        l=z.read("SHA256SUMS.txt").decode("ascii").splitlines()
        pins=dict(x.split("  ",1)[::-1] for x in l)
        need(len(l)==len(pins)==len(roles) and set(pins)==roles and all(H(z.read(n))==h for n,h in pins.items()) and
             all(Q.pin(a.proof/n,pins[n],2*1024*1024)==z.read(n) for n in roles-{"checkpoint_application_pins.json"}),
             "current proof made only from same published sealed/external checkpoint roles")
        j=VERIFY(z.read("checkpoint_application_pins.json"))
        need(j["components"]=={**M14_ROLES,"START_RU.html":a.html_sha,"serve.py":a.host_sha} and
             j["detached_receipt_sha256"]==a.receipt_sha and j["raw_capture_sha256"]==a.capture_sha,
             "durable trusted application/capture/receipt source pins")
    return {"sha256":CHECKPOINT,"CRC":12,"SHA_payload":11}

def offline_proof(a):
    q=a.proof
    cp=checkpoint(a)
    zb=Q.pin(q/"capture.zip",a.capture_sha,6*1024*1024)
    rec=VERIFY(Q.pin(q/"launcher_receipt.json",a.receipt_sha,8192))
    f,m,meta=Q.bind(zb,rec)
    need(meta["run_id"]!=M14_RUN,"do not count the M14 capture as a novel M15 UI run")
    Q.pin(a.rom,ROM,32768);Q.pin(a.mask,MASK,8192)
    hist=VERIFY(f["command_history.json"]);d=wire(meta,hist)
    act,res=Q.witnessed_rows(f,d);first,second=d[2]
    b0,b2=first["new"];orig,tape0=effective(b0,b2)
    need((b0,b2) not in ((716,562),BASE0) and second["new"]==BASE0 and
         f["initial_tape.csv"]==orig and f["effective_tape.csv"]==tape0 and
         m["initial_tape_sha256"]==M14_BASE and m["effective_tape_sha256"]==H(tape0) and
         m["transport"]=="NONE" and m["physical_measurement"] is False and m["rpm_live_change"] is False and
         m["raw_units_only"] is True and m["worker_sha256"]==WORKER and m["rom_sha256"]==ROM and m["mask_sha256"]==MASK,
         "exact distinct paused recipe, only fixed stock model inputs")
    proc=VERIFY((q/"external_proc.json").read_bytes())
    ss=VERIFY((q/"test_summary.json").read_bytes())
    choice=VERIFY((q/"actual_postpause_choice.json").read_bytes())
    expected_roles=["stock-paused-observer","stock-b25-rom","stock-b25-mask","initial_tape.csv","observed",str(HORIZON)]
    need(type(proc) is list and len(proc)==len(hist)-1,"separately observed local child before each actively held revision")
    for x,y in zip(proc,d[0]):
        need(x["process"]==rec["process"] and x["pidfd_alive"] is True and x["argv_roles"]==expected_roles and
             x["proc_state"]!="Z" and Q.subset(x,("revision","cycle","steps","native_seq"))==Q.subset(y,("revision","cycle","steps","native_seq")) and
             x["snapshot"]==y["fingerprint"],"actual PID reuse/start-time guard, cursor bound to external process tag")
    ex=VERIFY((q/"external_proc_exit.json").read_bytes())
    need(ex=={"exited":{"pidfd_exited":True,"process":rec["process"]},"watchFailure":None} and
         ss["status"]=="PASS" and ss["positive_starts"]==ss["externally_observed_processes"]==1 and
         ss["external_snapshots"]==len(proc) and ss["external_pidfd_exited"] is True and
         ss["header_and_source"]["csp_self"] is True and ss["header_and_source"]["html_sha256"]==a.html_sha and
         ss["header_and_source"]["serve_sha256"]==a.host_sha and ss["graphical_browser"] is False and
         ss["receipt"]==rec and ss["unchanged_original_rom_mask"] is True,
         "one new actual localhost UI-code worker and independent pidfd exit")
    need(choice["pause_nonce"]==first["authorization_nonce"] and
         choice["observed_cycle_before_choice"]==first["queue_cycle"] and
         choice["received_native_seq_before_choice"]==first["queue_seq"] and
         (choice["generated_adc0"],choice["generated_adc2"])==(b0,b2) and choice["delay_seconds_at_least"]==0.085 and
         Q.matches(choice["rng_witness_128bit"],Q.HEX32),"externally recorded treatment selected only after matching real pause")
    digest=bytes.fromhex(H((choice["pause_nonce"]+choice["rng_witness_128bit"]).encode("ascii")))
    # Driver's sequence-specific range oracle, recorded alongside application proof.
    n0=680+(digest[0]%72);n2=553+(digest[1]%67)
    if n0 in (687,716):n0+=1
    if n2==562:n2+=1
    need((n0,n2)==(b0,b2),"actual nonce-derived choice, not a startup/replay value")
    calls=VERIFY((q/"actual_http_transcript.json").read_bytes())
    ok=[r for r in calls if r.get("status")==200 and r["op"] not in ("release","export")]
    exports=[r for r in calls if r.get("status")==200 and r["op"]=="export"]
    no=[r for r in calls if r["status"]!=200]
    z=ok[-1]["response"];release_auth={**Q.subset(meta,IDS),"revision":d[0][-1]["revision"],"pause_nonce":z["pause_nonce"]}
    need([r["op"] for r in ok]==[x["op"] for x in hist] and len(exports)==2 and
         all(r["binary_sha256"]==rec["export_sha256"] and r["bytes"]==len(zb) and r["request"]==release_auth for r in exports) and
         [x["request"] for x in calls if x["status"]==200 and x["op"]=="release"]==[release_auth],
         "exact actual UI-click HTTP sequence, one start, final captured ZIP digest")
    need(len(no)==11 and [{"op":x["op"],"status":x["status"],"error":x["response"]["error"]} for x in no]==ss["denied"]
         and any(x["op"]=="/api/mvp03/run" and x["response"]["error"]=="PAUSE_RELEASE_BEFORE_SWITCHING" for x in no)
         and (calls[-1]["op"],calls[-1]["status"],calls[-1]["response"]["error"])==("export",409,"PAUSE_NO_ACTIVE_SESSION"),
         "actual stale/legacy interlocks and cleanup authority")
    need(all(H(json.dumps(x["response"],ensure_ascii=False,allow_nan=False,separators=(",",":")).encode("utf-8"))==
             x["actual_response_sha256"] for x in calls if "response" in x),"real HTTP response bytes reproduced from recorded field order")
    for x,h,s in zip(ok,hist,d[0]):
        y=x["response"]
        need(x["request"]==h["request"] and Q.subset(y,IDS)==Q.subset(meta,IDS) and y["process"]==rec["process"] and
             y["state"]==s and y["pause_nonce"]==h["next_pause_nonce"],"actual HTTP vs same private worker command and reply")
    need(z==VERIFY((q/"actual_seal_response.json").read_bytes()) and ok[0]["response"]==VERIFY((q/"actual_ready.json").read_bytes()) and
         z["receipt"]==rec and z["manifest_canonical"].encode()==f["manifest.json"] and z["manifest"]==m and m["pauses"]==d[0] and
         m["native_resume_boundaries"]==res,"seal graph exact source data and native continuation rows vs all touched states")
    term=m["terminal"]
    need(term["input_tape_rows"]==term["input_events_consumed"]==2064 and term["requested_horizon"]==HORIZON and
         term["steps"]==d[0][-1]["steps"] and term["observer_events"]==d[0][-1]["native_seq"] and term["terminal_tick"]==d[0][-1]["cycle"],
         "native terminal is same worker, not stale counters")
    v,_=eligible_reads(f,tape0,term,minimum_epochs=3)
    adc_pair(v,b0,b2);Q.check_adc_join(v,act)
    view=prove_points(m,v,act,d[2])
    visible=VERIFY((q/"visible_current_source.json").read_bytes())
    need(visible["graph_points"]==ss["graph_points"]==6 and visible["no_preseal_graph"] is True and
         ss["adc0_raw10"]==[433,b0,433] and ss["adc2_raw10"]==[349,b2,349],"actual display separation before/after sealing")
    for c in ("0","2"):
        ln=visible["adc"+c];series=view[c][1]
        need(f"ADC{c} · RAW10 {series['raw10']}" in ln and all(
            f"seq {r['seq']} · PC {r['pc_hex'].upper()} · такт {r['cycles']} · RAW {r['value_raw']}" in ln and
            f"{r['source_member']}:{r['source_line']} · SHA-256 {r['source_member_sha256']}" in ln
            for r in (series["apply"],series["sample"],series["read"])),
            "the recorded mock-DOM detail is sourced from the exact same native case")
    with patch("subprocess.Popen",side_effect=AssertionError("no process")),patch("socket.socket",side_effect=AssertionError("no socket")):
        p=importlib.import_module("paused_proof").verify(q/"capture.zip",rec,a.rom,a.mask)
        need(p["fresh_run"] is False and p["status"]=="VERIFIED_PAUSED_ARCHIVE_REOPENED","production reopen only; never present archive as new")
    neg={}
    def reject(name,fn,text):
        try:fn()
        except ValueError as ex:
            need(text in str(ex),"unrelated "+str(ex));neg[name]=str(ex)
        else:raise ValueError("invalid accepted "+name)
    g=copy.deepcopy(m);g["adc_epochs"]["adc2"][1]["first"]["high_read"]["source_line"]+=1
    reject("same RAW cross-source epoch, wrong actual line",lambda:prove_points(g,v,act,d[2]),"each UI sealed point")
    g=copy.deepcopy(m);g["adc_epochs"]["adc0"][0]["apply"]["seq"]=m["adc_epochs"]["adc0"][1]["apply"]["seq"]
    reject("same channel but staged epoch presented as boot",lambda:prove_points(g,v,act,d[2]),"each UI sealed point")
    g=copy.deepcopy(hist);g[1]["process"]["kernel_start_ticks"]+=1
    reject("PID reused with different kernel start",lambda:wire(meta,g),"kernel process identity changed")
    return {"fresh_at_captured_ui_only":True,"reopened_here_no_VM":True,"app_sha256":a.html_sha,"capture_sha256":a.capture_sha,
        "verified_checkpoint":cp,"actual_HTTP_denials":len(no),"same_read_only_export_bytes_twice":True,
        "receipt_sha256":a.receipt_sha,"run_id":meta["run_id"],"process":meta["process"],"live_child_snapshots":len(proc),
        "input_tape_initial_sha256":H(orig),"input_tape_effective_sha256":H(tape0),"terminal":term,
        "challenge":choice,"pc_pause_witnesses":res,"nonce_held_statuses":d[3],"sealed_actual_six_points":view,
        "native_ledger_and_adc":v,"same_archived_M14_redelivered":False,"negative_tests":neg,"physical":False}
def main():
    p=argparse.ArgumentParser(description=__doc__)
    for k in ("app","m14"):p.add_argument("--"+k,type=Path,required=True)
    for k in ("html-sha","host-sha"):p.add_argument("--"+k,required=True)
    for k in ("proof","rom","mask","checkpoint"):p.add_argument("--"+k,type=Path)
    for k in ("capture-sha","receipt-sha"):p.add_argument("--"+k)
    a=p.parse_args();s=static_application(a)
    if a.proof:s["actual_paused_execution"]=offline_proof(a)
    print(json.dumps(s,sort_keys=True,indent=2))
if __name__=="__main__":main()

