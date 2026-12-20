#!/usr/bin/env python3
"""Actual loopback and deterministic payload fixture checks. No original VM processes."""
import argparse,contextlib,copy,io,json,subprocess,tempfile,threading,time,unittest,zipfile
from datetime import datetime,timezone
from http.client import HTTPConnection
from pathlib import Path
from importlib.util import spec_from_file_location,module_from_spec
from unittest.mock import patch
import sys

def load(name,p):
    spec=spec_from_file_location(name,p)
    m=module_from_spec(spec);sys.modules[name]=m;spec.loader.exec_module(m)
    return m
def rb():
    return {**F.BASE_REQ,"request_nonce":"3"*32}
SID={"job_id":"f482job-"+"0"*32,"run_id":"f482lessonrun-"+"1"*32,"launcher_nonce":"2"*48}
STUB_GRAPH_SHA="4726d76e11dcde8525eb6dc52cbd645a9055f02ec92ccb3f4d9edfccf08294df"
CLOCK=datetime(2026,12,17,tzinfo=timezone.utc).isoformat()
class Holder:
    def __init__(self):self.closes=0;self.current="PREEXISTING_HOLDER"
    def close(self):self.closes+=1;self.current=None
class Fake:
    """Only fixture outputs for the production host path. No child or VM."""
    calls=[]
    def __init__(self,argv,cwd,stdin,stdout,**kw):
        self.pid=78437;self.calls.append(list(argv));self.stdout=stdout
        assert argv[-1]=="f482" and len(argv)==6 and stdin==subprocess.DEVNULL
        p=Path(argv[-2]);assert not p.exists();p.mkdir()
        for n,b in blobs.items():(p/n).write_bytes(b)
        stdout.write(blobs["summary.txt"]);stdout.flush()
    def __enter__(self):return self
    def __exit__(self,*_):return False
    def wait(self,timeout=None):return 0

def routed(server,path,request=None,token=True,origin=True,body=None):
    conn=HTTPConnection("127.0.0.1",server.server_port,timeout=5)
    head={"Origin":"http://"+server.host if origin else "http://other.invalid",
          "X-Bench-Token":server.token if token else "not-the-token","Content-Type":"application/json"}
    conn.request("POST",path,body=body if body is not None else json.dumps(request).encode(),headers=head)
    try:
        r=conn.getresponse();b=r.read()
        return r.status,b if r.getheader("Content-Type")=="application/zip" else json.loads(b)
    finally:conn.close()
def route(end):return F.URI_PREFIX+end

@contextlib.contextmanager
def http(host,work,pause=None):
    with host.LocalServer(("127.0.0.1",0),host.Handler) as s:
        s.host="127.0.0.1:"+str(s.server_port);s.token="correct-test-token"
        s.page="<html>test-only host shell; production HTML unchanged</html>"
        s.f482=work;s.fresh=Holder();s.lesson=Holder();s.f8ca=Holder();s.f13a=Holder()
        if pause is not None:s.paused_lab=pause
        th=threading.Thread(target=s.serve_forever,kwargs={"poll_interval":0.01},daemon=True);th.start()
        try:yield s
        finally:s.shutdown();th.join(3)

class Tests(unittest.TestCase):
    def setUp(self):
        self.root=tempfile.TemporaryDirectory(prefix="f482-host-check-")
        self.work=F.Lesson(Path(self.root.name),args.rom,args.mask)
        Fake.calls=[]
    def tearDown(self):
        self.work.close();self.root.cleanup()

    def test_01_pinned_source_archive_and_fixture_graph_projection(self):
        snap=self.work.source
        self.assertEqual(snap.control_receipt["run_id"],"f482run-2e5e0273884aafe9e78598af5e63388e")
        self.assertFalse((F.ASSETS/"B").exists())
        self.assertEqual({p.relative_to(F.ASSETS).as_posix() for p in F.ASSETS.rglob("*") if p.is_file()},
                         {"qualification_receipt.json","qualified_native_checker.py","input_tape.csv","f482_fixed_observer",
                          *("archived_control/"+n for n in F.NAMES)})
        pr,term=F.live_pair(snap,blobs);g=F.graph(snap,blobs,pr,SID)
        self.assertEqual(F.sha(F.canon(g)),STUB_GRAPH_SHA)
        self.assertEqual(term["model_tick"],7200020)
        A,B=g["lanes"]
        self.assertEqual([A["role"],B["role"]],[F.OLD_MODE,F.MODE])
        self.assertEqual([A["fresh_run"],B["fresh_run"]],[False,True])
        self.assertEqual([len(B["series"][x]) for x in F.SERIES],[3,2,5,2,1])
        self.assertEqual([x["raw"] for x in B["series"]["cell"]],[67,66,66])
        self.assertEqual([x["pc"] for x in B["series"]["cell"]],["36F0","3703","3722"])
        self.assertEqual([x["cycle"] for x in B["markers"]],[5516150,5516162])
        self.assertEqual(B["series"]["cell"][0]["view_read_source"]["native_row"]["stock_raw"],"66")
        self.assertIsNone(B["series"]["cell"][1]["view_read_source"])
        self.assertEqual(B["series"]["r20"][2]["previous_raw"],32828)
        self.assertEqual(B["series"]["consumedAD"][0]["af_reference_raw"],66)

    def test_02_invalid_HTTP_before_all_slot_changes(self):
        with http(S,self.work) as s,patch.object(F.subprocess,"Popen",side_effect=AssertionError("unexpected native")) as p:
            for body,code in [({**rb(),"row_index":6},409),({**rb(),"expected_old_raw":67},409),
                              ({**rb(),"new_raw":True},409),({**rb(),"address":0xf482},409),
                              ({**rb(),"profile":"anything"},409),({**rb(),"request_nonce":"3"},409),([],409)]:
                self.assertEqual(routed(s,route("run"),request=body)[0],code)
            self.assertEqual(routed(s,route("run"),request=rb(),origin=False)[0],403)
            self.assertEqual(routed(s,route("run"),request=rb(),token=False)[0],403)
            self.assertEqual(routed(s,route("run"),body=b'{"x":1,"x":2}')[0],400)
            self.assertEqual(routed(s,"/api/mvp03/f482-lesson/bytes",request=rb())[0],404)
            self.assertEqual([x.closes for x in (s.fresh,s.lesson,s.f8ca,s.f13a)],[0,0,0,0])
            self.assertEqual(p.call_count,0);self.assertFalse(self.work.used)

    def test_03_pin_mutation_cannot_retire_or_consume_nonce(self):
        imported=F.ASSETS/"input_tape.csv"
        fake=Path(self.root.name)/"input_tape.csv";fake.write_bytes(imported.read_bytes()[:-1]+b"x")
        orig=F.reg;trace=[]
        def guard(p,*a,**k):
            return orig(fake,*a,**k) if Path(p)==imported else orig(p,*a,**k)
        with patch.object(F,"reg",side_effect=guard),patch.object(F.subprocess,"Popen",side_effect=AssertionError("unexpected")) as p:
            with self.assertRaisesRegex(ValueError,"F482_PIN_OR_SIZE"):self.work.run(rb(),lambda:trace.append(True))
        self.assertEqual(p.call_count,0);self.assertEqual(trace,[]);self.assertEqual(self.work.used,set())

    def test_04_http_switch_replay_cross_recipe_and_archive_reopen_from_fixture(self):
        with http(S,self.work) as s,patch.object(F.subprocess,"Popen",side_effect=Fake) as p,patch.object(F,"fresh_ids",return_value=dict(SID)):
            code,out=routed(s,route("run"),request=rb())
            self.assertEqual(code,200);self.assertEqual(out["scope"],F.SCOPE);self.assertEqual(p.call_count,1)
            self.assertEqual([x.closes for x in (s.fresh,s.lesson,s.f8ca,s.f13a)],[1,1,1,1])
            self.assertEqual([Path(x).name for x in Fake.calls[0][:5]],["worker","rom","mask","tape","observed"])
            self.assertEqual(routed(s,route("run"),request=rb()),(409,{"status":"error","error":"F482_REQUEST_REPLAY"}))
            before=self.work.current
            self.assertEqual(routed(s,"/api/mvp03/run",request={"schema":"not-stock"})[0],409)
            self.assertIs(self.work.current,before)
            self.assertEqual(routed(s,route("release"),request={**SID,"run_id":"f13arun-"+"1"*32})[0],409)
            self.assertIs(self.work.current,before)
            code,g=routed(s,route("graph"),request=SID);self.assertEqual(code,200)
            self.assertEqual(F.sha(g["graph_canonical"].encode("ascii")),STUB_GRAPH_SHA)
            self.assertEqual(F.sha(out["manifest_canonical"].encode("ascii")),out["manifest_sha256"])
            code,blob=routed(s,route("export"),request=SID);self.assertEqual(code,200)
            cap=Path(self.root.name)/"fixture-reopen.zip";cap.write_bytes(blob)
            r={k:out[k] for k in F.REC_KEYS}
            reopened=F.verify_bundle(cap,r,args.rom,args.mask)
            self.assertFalse(reopened["new_run"]);self.assertFalse(reopened["fresh_run"])
            self.assertEqual(reopened["evidence"]["later_stock_F482_reread_raw"],[66,66])
            with zipfile.ZipFile(cap) as z:actual=set(z.namelist())
            self.assertEqual(actual,set(F.META_CAP)|{"observed/"+n for n in F.NAMES})
            self.assertEqual(len(actual),15)
            self.assertEqual(routed(s,route("release"),request=SID)[0],200)
            self.assertEqual(routed(s,route("graph"),request=SID)[0],409)
            self.assertIsNone(self.work.current)
            self.assertEqual(p.call_count,1)

    def test_05_detached_forgery_and_equal_raw_cell_refusal(self):
        m=self.work.source
        proc={"pid":78437,"start_utc":CLOCK,"end_utc":CLOCK,"elapsed_monotonic_ns":1,"exit":0,
              "stdout_sha256":F.sha(blobs["summary.txt"])}
        payload,manifest,mb,gb=F.outputs(m,blobs,rb(),SID,proc,blobs["summary.txt"])
        canonical=F.packed(payload,mb);rc=F.receipt(SID,rb(),mb,gb,canonical)
        p=Path(self.root.name)/"forged.zip";p.write_bytes(canonical)
        with self.assertRaisesRegex(ValueError,"F482_DETACHED_RECIPE_RECEIPT_REQUIRED"):
            F.verify_bundle(p,{**rc,"schema":"motronic405-f13a-lesson-receipt.v1"},args.rom,args.mask)
        x=F.parse(gb)
        x["lanes"][1]["series"]["r20"][2]["previous_raw"]=32829
        alt={**payload,"graph.json":F.canon(x)}
        alt_manifest={**manifest,"files":F.describe(alt)}
        y=F.packed(alt,F.canon(alt_manifest));p.write_bytes(y)
        with self.assertRaisesRegex(ValueError,"F482_EXTERNAL_EXPORT_SHA_MISMATCH"):
            F.verify_bundle(p,rc,args.rom,args.mask)
        changed=F.receipt(SID,rb(),F.canon(alt_manifest),alt["graph.json"],y)
        with self.assertRaisesRegex(ValueError,"F482_NATIVE_GRAPH_RECONSTRUCTION"):
            F.verify_bundle(p,changed,args.rom,args.mask)
        need=blobs["view_reads.csv"]
        planted={**blobs,"view_reads.csv":need.replace(b";f482;f482;",b";f483;f483;",1)}
        with self.assertRaisesRegex(ValueError,"SEPARATE_EXACT_GUARD_LEDGER"):
            F.live_pair(m,planted)

    def test_06_paused_real_lab_class_and_real_non_VM_holder_survive_request(self):
        import paused_runtime as P
        import paused_contract as C
        lab=P.Lab(Path(self.root.name),args.paused_candidate/"paused_worker",args.rom,args.mask)
        # Real child PID and real Lab/Active.close/auth/expire methods, but child is a sleeping sentinel,
        # NOT a stock VM and cannot receive actual model commands.
        child=subprocess.Popen([sys.executable,"-I","-c","import time; time.sleep(25)"],
                                stdin=subprocess.PIPE,stdout=subprocess.PIPE,stderr=subprocess.DEVNULL)
        x=P.Active.__new__(P.Active);x.child=child;x.manager=lab;x.pidfd=None;x.err=None;x.sealed=None
        x.tmp=tempfile.TemporaryDirectory(dir=self.root.name,prefix="paused-runtime-sentinel-")
        x.root=Path(x.tmp.name);x.started=x.last=time.monotonic_ns()
        x.ids={"job_id":"liveadcjob-"+"1"*32,"run_id":"liveadcrun-"+"2"*32,"launcher_nonce":"3"*48}
        x.revision_nonce="4"*32;x.state={"status":"PAUSED","revision":1,"cycle":270004,"pid":child.pid}
        lab.active=x
        # Valid pause release uses actual paused runtime authorization.
        pids={**x.ids,"pause_nonce":x.revision_nonce,"revision":1}
        try:
            with http(SP,self.work,lab) as s,patch.object(F.subprocess,"Popen",side_effect=AssertionError("unexpected VM")) as vm:
                for b in (rb(),{"row_index":6},[],{**rb(),"expected_old_raw":200}):
                    c,o=routed(s,route("run"),request=b)
                    self.assertEqual((c,o["error"]),(409,"PAUSE_RELEASE_BEFORE_SWITCHING"))
                self.assertEqual(routed(s,route("run"),request=rb(),token=False)[0],403)
                self.assertEqual(routed(s,route("release"),request={**SID,"run_id":"liveadcrun-"+"2"*32})[0],409)
                self.assertEqual(routed(s,C.PREFIX+"release",request={**pids,"pause_nonce":"5"*32})[0],409)
                self.assertIs(lab.active,x);self.assertIsNone(child.poll())
                self.assertEqual(x.state["revision"],1);self.assertEqual(x.revision_nonce,"4"*32)
                self.assertFalse(self.work.used);self.assertEqual(vm.call_count,0)
                self.assertEqual([y.closes for y in (s.fresh,s.lesson,s.f8ca,s.f13a)],[0,0,0,0])
                self.assertEqual(routed(s,C.PREFIX+"release",request=pids)[0],200)
                self.assertIsNone(lab.active);self.assertIsNotNone(child.poll())
        finally:
            lab.close()
            if child.poll() is None:child.kill();child.wait(timeout=2)
            if child.stdin and not child.stdin.closed:child.stdin.close()
            if child.stdout and not child.stdout.closed:child.stdout.close()
            x.tmp.cleanup()

    def test_07_valid_pause_start_retires_exact_F482_slot_bad_does_not(self):
        import paused_runtime as P
        import paused_contract as C
        lab=P.Lab(Path(self.root.name),args.paused_candidate/"paused_worker",args.rom,args.mask)
        def dummy(*_):
            z=Holder();z.sealed={"fixture_only":True};z.last=time.monotonic_ns()
            z.report=lambda: {"status":"PAUSE_TEST_STUB_NO_NATIVE"};return z
        # Genuine host dispatch and actual Lab.start preflight, then an explicit stub replacing native spawn.
        self.work.current=F.Active(tempfile.TemporaryDirectory(dir=self.root.name),SID,{},b"",b"")
        try:
            with http(SP,self.work,lab) as s,patch.object(P,"Active",side_effect=dummy) as p:
                req={"schema":C.START,"profile":C.PROFILE,"request_nonce":"6"*32}
                self.assertEqual(routed(s,C.PREFIX+"start",request={**req,"request_nonce":"bad"})[0],409)
                self.assertIsNotNone(self.work.current);self.assertEqual(p.call_count,0)
                self.assertEqual(routed(s,C.PREFIX+"start",request=req),(200,{"status":"PAUSE_TEST_STUB_NO_NATIVE"}))
                self.assertIsNone(self.work.current)
                self.assertEqual([z.closes for z in (s.fresh,s.lesson,s.f8ca,s.f13a)],[1,1,1,1])
                self.assertEqual(p.call_count,1)
        finally:lab.close()

    def test_08_pinned_stable_and_pause_patch_unchanged_HTML(self):
        import install_f482 as I
        self.assertEqual(F.sha((args.installed/"START_RU.html").read_bytes()),I.APP_HTML)
        self.assertEqual(F.sha((args.paused_candidate/"START_RU.html").read_bytes()),I.PAUSE_CANDIDATE_HTML)
        self.assertEqual(F.sha((args.paused_candidate/"serve.py").read_bytes()),I.PAUSE_CANDIDATE_HOST)
        self.assertEqual(I.patch_host((args.paused_candidate/"serve.py").read_bytes())[0],args.paused_host.read_bytes())
        self.assertEqual(F.sha((args.installed/"serve.py").read_bytes()),"74e3ce69bed521061f82e446ba5cedccd21646201f87d874941c8ebf65ba5634")
        with self.assertRaisesRegex(ValueError,"F482_EXACT_HOST_PREIMAGE_NO_GUESS_REBASE"):
            I.patch_host((args.paused_candidate/"serve.py").read_bytes()+b"\n")

if __name__=="__main__":
    arg=argparse.ArgumentParser()
    for n in ("installed","rom","mask","m14-raw","paused-candidate","paused-host"):
        arg.add_argument("--"+n,type=Path,required=True)
    args=arg.parse_args()
    for n,z in vars(args).items():setattr(args,n,z.resolve())
    sys.path[:0]=[str(args.installed),str(args.paused_candidate),str(Path(__file__).resolve().parent)]
    import f482_lesson as F
    S=load("f482_stable_test_host",args.installed/"serve.py")
    SP=load("f482_paused_test_host",args.paused_host)
    needhash=F.reg(args.m14_raw,1024*1024,F.M14_RAW_SHA)
    with zipfile.ZipFile(io.BytesIO(needhash)) as z:
        blobs={n:z.read("B/native/"+n) for n in F.NAMES}
    result=unittest.TextTestRunner(verbosity=2).run(unittest.defaultTestLoader.loadTestsFromTestCase(Tests))
    if not result.wasSuccessful():raise SystemExit(1)
