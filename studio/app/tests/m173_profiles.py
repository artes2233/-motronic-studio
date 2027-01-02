"""Ordinary locked-down Headless API, with the real packaged worker and exact
archive files. CPU observation is not a live ECU session or engine start."""
import hashlib, json, os, pathlib, re, subprocess, sys, tempfile, urllib.request, urllib.error

dll=pathlib.Path(sys.argv[1]).resolve()
archive=pathlib.Path(sys.argv[2]).resolve()
stock=pathlib.Path(sys.argv[3]).resolve()
digest=lambda d:hashlib.sha256(d).hexdigest()
expected=[
    ("KAT.BIN","92307b09c3573b0b95fc925ecdabf13f4f28b5baa5565bf2eaed80a31c417daf","0261203660","1267355934","1432521","M43 B16"),
    ("M43.BIN","50e30e78bf4af8ec78658d3a1c46cc979d68e56ee9a05e4c622abf59d5f0f530","0261203661","1267358788","1432060","M43 B18"),
    ("M43_KAT.BIN","119440ac26873b94d871f5131676266c38193dd12895bccf5498c859e8df7a8c","0261203661","1267358788","1432060","M43 B18"),
]
with tempfile.TemporaryDirectory(prefix="m173profile-") as td:
    env=dict(os.environ,MOTRONIC_PROJECTS=td,MOTRONIC_PORTS="none")
    p=subprocess.Popen(["dotnet",str(dll)],stdout=subprocess.PIPE,stderr=subprocess.PIPE,text=True,env=env)
    try:
        url=p.stdout.readline().strip()
        assert url.startswith("http://127.0.0.1:"),url
        html=urllib.request.urlopen(url,timeout=5).read().decode()
        key=re.search(r'name="studio-key" content="([0-9A-F]+)"',html).group(1)
        def api(path, data=None, raw=False, status=200):
            req=urllib.request.Request(url+"/api/"+path,data,headers={"X-Key":key})
            try:
                with urllib.request.urlopen(req,timeout=45) as resp:
                    assert resp.status==status,(path,resp.status)
                    out=resp.read()
            except urllib.error.HTTPError as e:
                assert e.code==status,(path,e.code,e.read())
                out=e.read()
            return out if raw else json.loads(out)
        # Wrong profile cannot launch even a CPU-only observation.
        assert api("m173/cpu",b"")["reason"]=="WRONG_PROFILE"
        for filename,sha,hw,sw,bmw,motor in expected:
            image=(archive/filename).read_bytes()
            assert digest(image)==sha,(filename,digest(image))
            api("open?name="+filename,image)
            state=api("state"); b=state["file"]["block"]
            assert b["id"]=="m17_660" and not b["bench"] and not b["diag"] and b["tune"] is None and not b["carBauds"],b
            assert state["source"]=="none" and state["frame"] is None
            passport=api("passport"); m=passport["m173"]
            assert (passport["hw"],passport["sw"],passport["bmw"],passport["program"])==(hw,sw,bmw,sw),passport
            assert (m["hardware"],m["software"],m["bmw"])==(hw,sw,bmw)
            assert m["identity"]=="EXACT_ARCHIVE" and m["exactArchive"] and m["cpuProbeEligible"] and motor in m["engineHint"],m
            assert passport["sumsBad"]==0
            raw=api("raw/inspect",image)
            assert raw["recognition"]=="SUPPORTED_LAYOUT" and raw["reference"]=="EXACT_REFERENCE" and raw["integrity"]=="PASS",raw
            assert (raw["headerHardware"],raw["headerSoftware"],raw["headerBmw"])==(hw,sw,bmw)
            assert "SAB80C535" in raw["detected"]["cpu"] and not raw["canExecute"],raw
            # Actual worker's one-shot bounded observation; no engine/frame.
            probe=api("m173/cpu",b"")
            assert (probe["status"],probe["source"],probe["engine"],probe["sha256"])==("OBSERVED","CPU_ONLY","NOT_RUN",sha),probe
            assert (probe["hardware"],probe["software"],probe["revision"])==(hw,sw,state["file"]["revision"]),probe
            assert (probe["instructions"],probe["cycles"],probe["stop"],probe["adcSamples"],probe["rom"])==(12,18,"EXTERNAL_OUTPUT_UNMODELED",0,"UNCHANGED"),probe
            assert re.fullmatch("[0-9a-f]{32}",probe["runId"]),probe
            assert probe["mapReads"]=={"source":"CPU_MOVC_COVERAGE","scope":"RESET_TO_STATUS","runId":probe["runId"],"cells":[]},probe
            port=probe["portReads"]
            assert port["source"]=="CPU_PIN_LATCH" and port["scope"]=="RESET_TO_STATUS" and port["runId"]==probe["runId"],port
            assert port["s500"]==port["physicalSpark"]=="UNAVAILABLE",port
            for pin in ["p12","p13","p15"]:
                assert port[pin]=={"edges":0,"completeLow":0,"zeroWidth":0,"openLow":False},port
            assert api("cal")["m173Sha256"]==sha
            after=api("state")
            assert after["file"]["revision"]==state["file"]["revision"] and after["source"]=="none" and after["frame"] is None,after
            assert api("save",raw=True)==image
            refusal=api("ecu/start?coolant=20",b"",status=400)
            assert "error" in refusal,refusal
            assert api("state")["source"]=="none"
            print(f"PASS {hw[-3:]}/{sw[-4:]} {filename}, exact export, CPU {probe['instructions']}/{probe['cycles']} {probe['stop']}; engine NOT_RUN",flush=True)
        # A single ordinary fuel table cell, changed OFFLINE via app. Header
        # remains apparent but exact reference qualification must be lost.
        base=(archive/"M43_KAT.BIN").read_bytes()
        at=19192
        next_value=base[at]^1
        edit=json.dumps({"addr":at,"expected":f"{base[at]:02x}","next":f"{next_value:02x}"}).encode()
        # Content-Type is needed for JSON by ASP.NET.
        req=urllib.request.Request(url+"/api/write",edit,headers={"X-Key":key,"Content-Type":"application/json"})
        with urllib.request.urlopen(req,timeout=15) as resp:
            assert resp.status==200
        changed=api("passport")
        assert changed["m173"]["identity"]=="HEADER_ONLY" and not changed["m173"]["cpuProbeEligible"],changed
        deny=api("m173/cpu",b"");assert deny["reason"]=="IMAGE_CHANGED" and deny["status"]=="UNAVAILABLE" and deny["engine"]=="NOT_RUN",deny
        assert deny.get("mapReads") is None and deny.get("portReads") is None and deny.get("runId") is None
        assert api("state")["frame"] is None
        api("open?name=7951.bin",stock.read_bytes())
        assert api("passport")["m173"] is None
        assert api("m173/cpu",b"")["reason"]=="WRONG_PROFILE"
        print("PASS changed image refused, no stale status outside M1.7.3, 7951 identity unaffected.",flush=True)
    finally:
        p.terminate()
        try:p.wait(timeout=10)
        except subprocess.TimeoutExpired:p.kill();p.wait()
