"""Run one deliberately started paused model through its optional loopback addon."""
import argparse,copy,hashlib,json,os,re,secrets,select,subprocess,time,urllib.error,urllib.request
from pathlib import Path
import paused_contract as C
import paused_proof as P
import fresh_bridge as F

def sha(b):return hashlib.sha256(b).hexdigest()

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--single-positive",action="store_true")
    for k in ("app","rom","mask","out"):p.add_argument("--"+k,required=True,type=Path)
    a=p.parse_args()
    if not a.single_positive:p.error("--single-positive required")
    app=a.app.resolve();rom=a.rom.resolve();mask=a.mask.resolve();out=a.out.resolve()
    out.mkdir(mode=0o700,exist_ok=False)
    observed=[];calls=[];denials=[];starts=0
    def save(name,x):
        raw=x if type(x) is bytes else (json.dumps(x,sort_keys=True,indent=2)+"\n").encode()
        F.write(out/name,raw)
    before=[sha(p.read_bytes()) for p in (rom,mask)]
    pidfd=None
    log=(out/"loopback.stderr").open("xb")
    host=subprocess.Popen(["python3","-B",str(app/"serve.py"),"--paused-lab","--rom",str(rom),"--mask",str(mask),"--port","0"],
            stdin=subprocess.DEVNULL,stdout=subprocess.PIPE,stderr=log,close_fds=True)
    try:
        if not select.select([host.stdout],[],[],10)[0]:raise RuntimeError("loopback did not start")
        url=host.stdout.readline().decode().strip()
        assert re.fullmatch(r"http://127\.0\.0\.1:\d+/",url),url
        response=urllib.request.urlopen(url,timeout=5)
        html=response.read().decode()
        assert response.status==200 and "connect-src 'self'" in response.headers["Content-Security-Policy"]
        secret=re.search(r'<meta name="m405-local-token" content="([a-zA-Z0-9_-]{43})"',html)[1]
        headers={"Content-Type":"application/json","Origin":url[:-1],"X-Bench-Token":secret,"Sec-Fetch-Site":"same-origin"}
        def action(op,req=None,want=200,mark=None,override=None):
            nonlocal starts
            root=url[:-1]+C.PREFIX
            if op.startswith("../"):
                root=url[:-1]+"/api/mvp03/";op=op[3:]
            if op=="start" and want==200:
                starts+=1;assert starts==1,"exactly one accepted start"
            options={**headers,**(override or {})}
            try:
                with urllib.request.urlopen(urllib.request.Request(root+op,data=F.canonical(req),headers=options,method="POST"),timeout=19) as r:
                    b=r.read(F.EXPORT_MAX+1);status=r.status
            except urllib.error.HTTPError as e:b=e.read(8192);status=e.code
            if status!=want:
                save(f"unexpected_{len(calls):02d}.json",{"op":op,"http":status,"body":b.decode(errors="replace")[:650],"expected":want})
                raise AssertionError((op,status,want,b[:600]))
            if op=="export" and status==200:
                calls.append({"op":op,"request":req,"status":status,"binary_sha256":sha(b),"bytes":len(b)})
                return b
            x=F.parse(b);calls.append({"op":op,"request":req,"status":status,"response":x,"actual_response_sha256":sha(b)})
            if want!=200:
                assert mark is None or mark in x.get("error",""),(mark,x)
                denials.append({"op":op,"status":status,"reason":x.get("error")})
            return x
        def auth(v):return {**{k:v[k] for k in C.IDS},"revision":v["state"]["revision"],"pause_nonce":v["pause_nonce"]}
        def child(v):
            nonlocal pidfd
            x=v["process"];pid=x["pid"];at=Path("/proc")/str(pid)
            if pidfd is None:pidfd=os.pidfd_open(pid)
            assert not select.select([pidfd],[],[],0)[0],"same external process must still be alive"
            stat=(at/"stat").read_text().rsplit(")",1)[1].split()
            y={"pid":pid,"parent_pid":int(stat[1]),"kernel_start_ticks":int(stat[19]),
               "exe_sha256":sha((at/"exe").read_bytes())}
            assert y==x and y["parent_pid"]==host.pid and y["exe_sha256"]==C.WORKER
            assert y["pid"]==v["state"]["pid"]
            argv=(at/"cmdline").read_bytes().split(b"\0")
            assert len(argv)==7 and argv[-2]==str(C.HORIZON).encode() and argv[-1]==b"",argv
            names=[Path(p.decode()).name for p in argv[:-2]]
            assert names==["stock-paused-observer","stock-b25-rom","stock-b25-mask","initial_tape.csv","observed"],names
            observed.append({"revision":v["state"]["revision"],"cycle":v["state"]["cycle"],"steps":v["state"]["steps"],
                     "native_seq":v["state"]["native_seq"],"snapshot":v["state"]["fingerprint"],"process":y,
                     "pidfd_alive":True,"proc_state":stat[0],"argv_roles":[*names,str(C.HORIZON)]})
        src={"schema":C.START,"profile":C.PROFILE,"request_nonce":secrets.token_hex(16)}
        action("start",{**src,"path":"never-used"},409,"PAUSE_START_EXACT_FIELDS")
        action("start",src,403,override={"Origin":"http://untrusted.invalid"})
        action("start",src,403,override={"X-Bench-Token":"0"*43})
        action("stage",{},409,"PAUSE_NO_ACTIVE_SESSION")
        s=action("start",src);child(s)
        assert s["initial_tape_sha256"]==C.BASE_TAPE and s["state"]["revision"]==0 and s["state"]["cycle"]==0
        save("actual_ready.json",s)
        action("start",{**src,"request_nonce":secrets.token_hex(16)},409,"PAUSE_RELEASE_EXISTING_SESSION_FIRST")
        action("../run",{},409,"PAUSE_RELEASE_BEFORE_SWITCHING")
        p1=action("advance",{**auth(s),"target_model_cycle":1217031});child(p1)
        time.sleep(.085)
        p1b=action("status",auth(p1));child(p1b)
        assert C.immutable_pause(p1["state"],p1b["state"]) and p1b["state"]["pending"]==0
        # The treatment is selected only after that real worker pause. It is absent
        # from start JSON, initial tape and the earlier M13 archival trajectory.
        entropy=secrets.token_hex(16)
        d=hashlib.sha256((p1b["pause_nonce"]+entropy).encode()).digest()
        b0=680+d[0]%72
        if b0==687:b0=688
        b2=560+d[1]%66
        save("actual_postpause_choice.json",{"delay_seconds_at_least":0.085,"pause_nonce":p1b["pause_nonce"],
            "observed_cycle_before_choice":p1b["state"]["cycle"],"received_native_seq_before_choice":p1b["state"]["native_seq"],
            "rng_witness_128bit":entropy,"generated_adc0":b0,"generated_adc2":b2})
        a1={**auth(p1b),"target_model_cycle":1753111,"expected_old_adc0":433,"expected_old_adc2":349,"new_adc0":b0,"new_adc2":b2}
        action("stage",{**a1,"channel":1},409,"PAUSE_COMMAND_EXACT_FIELDS")
        action("stage",{**a1,"target_model_cycle":p1b["state"]["cycle"]},409,"PAUSE_STAGE_FUTURE")
        action("stage",{**a1,"new_adc0":768},409,"PAUSE_ADC0_RAW10_RANGE")
        action("stage",{**a1,"expected_old_adc2":350},409,"PAUSE_EXPECTED_OLD_ADC2")
        action("stage",{**a1,"launcher_nonce":"0"*48},409,"PAUSE_FOREIGN_OR_STALE_SESSION")
        q1=action("stage",a1);child(q1)
        assert q1["state"]["pending"]==1 and C.immutable_pause(q1["state"],p1b["state"])
        action("stage",a1,409,"PAUSE_STALE_REVISION")
        action("export",auth(q1),409,"PAUSE_EXPORT_REQUIRES_SEAL")
        action("seal",auth(q1),409,"PAUSE_SEAL_NOT_COMPLETE")
        q1b=action("status",auth(q1));child(q1b)
        assert q1b["state"]["pending"]==1 and C.immutable_pause(q1["state"],q1b["state"])
        p2=action("advance",{**auth(q1b),"target_model_cycle":2731357});child(p2)
        assert p2["state"]["applied_pairs"]==1 and p2["state"]["sample_seen"]==3 and (p2["state"]["raw0"],p2["state"]["raw2"])==(b0,b2)
        action("advance",{**auth(q1),"target_model_cycle":2731357},409,"PAUSE_STALE_REVISION")
        time.sleep(.085)
        p2b=action("status",auth(p2));child(p2b)
        assert C.immutable_pause(p2["state"],p2b["state"])
        q2=action("stage",{**auth(p2b),"target_model_cycle":2982129,"expected_old_adc0":b0,"expected_old_adc2":b2,
                           "new_adc0":433,"new_adc2":349});child(q2)
        assert q2["state"]["pending"]==1 and C.immutable_pause(q2["state"],p2b["state"])
        end=action("advance",{**auth(q2),"target_model_cycle":C.HORIZON});child(end)
        z=action("seal",auth(end))
        rec=z["receipt"];b=action("export",auth(z))
        assert sha(b)==rec["export_sha256"] and sha(z["manifest_canonical"].encode())==rec["manifest_sha256"]
        # Preserve exact actual bytes and detached launch response before further checks.
        save("capture.zip",b);save("launcher_receipt.json",F.canonical(rec))
        save("actual_seal_response.json",z);save("actual_http_transcript.json",calls);save("external_proc.json",observed)
        assert select.select([pidfd],[],[],0)[0],"sealed process must have exited"
        assert all(x["process"]==rec["process"] for x in observed) and len(observed)==9
        r=P.verify(out/"capture.zip",rec,rom,mask)
        assert r["fresh_run"] is False and len(r["proof"]["adc_epochs"]["adc0"])==len(r["proof"]["adc_epochs"]["adc2"])==3
        assert [x["raw10"] for x in r["proof"]["adc_epochs"]["adc0"]]==[433,b0,433]
        assert [x["raw10"] for x in r["proof"]["adc_epochs"]["adc2"]]==[349,b2,349]
        assert [x["first"]["high_read"]["value_raw"] for x in r["proof"]["adc_epochs"]["adc0"]]==[108,b0>>2,108]
        assert [x["first"]["high_read"]["value_raw"] for x in r["proof"]["adc_epochs"]["adc2"]]==[87,b2>>2,87]
        assert r["proof"]["terminal"]["input_events_consumed"]==2064 and len(r["proof"]["native_resume_boundaries"])==3
        action("release",auth(z))
        action("export",auth(z),409,"PAUSE_NO_ACTIVE_SESSION")
        assert [sha(p.read_bytes()) for p in (rom,mask)]==before
        save("verified_archive.json",r)
        save("test_summary.json",{"status":"PASS","positive_worker_starts":starts,"actual_localhost":True,"graphical_browser":False,
            "external_pid_snapshots":len(observed),"external_pidfd_exited_after_seal":True,"denied_requests":denials,
            "adc0_raw10":[433,b0,433],"adc2_raw10":[349,b2,349],"terminal":r["proof"]["terminal"],"receipt":rec})
        print("PASS one actual localhost Popen/VM; 9 external same-process observations, 3 native resume boundaries; sealed ADC0/2.")
        print("PASS",len(denials),"guarded requests; exact export/receipt; archive replay without fresh semantics.")
    finally:
        if pidfd is not None:os.close(pidfd)
        if host.poll() is None:
            host.terminate()
            try:host.wait(timeout=3)
            except subprocess.TimeoutExpired:host.kill();host.wait()
        host.stdout.close();log.close()

if __name__=="__main__":main()

