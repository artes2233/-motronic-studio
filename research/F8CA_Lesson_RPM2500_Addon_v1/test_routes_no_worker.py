#!/usr/bin/env python3
"""Network guards and slot isolation, with zero native VM executions."""
import argparse,contextlib,copy,hashlib,http.client,json,re,selectors,shutil,subprocess,sys,tempfile,threading,unittest
from pathlib import Path
from unittest.mock import patch
from urllib.parse import urlparse

def call(host,path,p=None,method="POST",custom=None,token="missing",raw=None):
    dynamic={"Host":host,"Origin":"http://"+host,"X-Bench-Token":token,
             "Content-Type":"application/json","Sec-Fetch-Site":"same-origin"}
    dynamic.update(custom or {})
    if raw is None and p is not None:raw=json.dumps(p,separators=(",",":")).encode()
    c=http.client.HTTPConnection(host,timeout=4)
    try:
        c.request(method,path,body=raw,headers=dynamic)
        r=c.getresponse()
        return r.status,dict(r.getheaders()),r.read()
    finally:c.close()

def err(triple):
    return (triple[0],json.loads(triple[2]).get("error"))

@contextlib.contextmanager
def real_server():
    argv=[sys.executable,"-B",str(args.installed/"serve.py"),"--port","0","--rom",str(args.rom),"--mask",str(args.mask)]
    with subprocess.Popen(argv,stdout=subprocess.PIPE,stderr=subprocess.PIPE,text=True) as p:
        try:
            with selectors.DefaultSelector() as s:
                s.register(p.stdout,selectors.EVENT_READ)
                if not s.select(5):raise RuntimeError("server readiness timeout")
                first=p.stdout.readline().strip()
            if not first.startswith("http://127.0.0.1:"):
                raise RuntimeError(p.stderr.read())
            host=urlparse(first).netloc
            status,h,body=call(host,"/",method="GET")
            assert status==200
            src=body.decode()
            # Read the actual distributed token from the one normal HTML response.
            m=re.search(r'<meta name="m405-local-token" content="([A-Za-z0-9_-]+)"',src)
            if not m:raise RuntimeError("The pinned homepage has no local token meta")
            yield host,m.group(1),h
        finally:
            if p.poll() is None:p.terminate()
            p.wait(timeout=4)

class NoWorkerTest(unittest.TestCase):
    def valid(self,token="0123456789abcdef0123456789abcdef"):
        return {**F.BASE_REQ,"request_nonce":token}
    def ids(self):
        return {"job_id":"f8cajob-"+"1"*32,"run_id":"f8carun-"+"2"*32,"launcher_nonce":"3"*48}

    def test_01_actual_installed_server_negative_only(self):
        with real_server() as (host,t,headers):
            self.assertIn("connect-src 'self'",headers["Content-Security-Policy"])
            self.assertIn("frame-ancestors 'none'",headers["Content-Security-Policy"])
            self.assertEqual(headers["Cache-Control"],"no-store")
            self.assertEqual(call(host,F.URI_PREFIX+"run",method="GET",token=t)[0],404)
            self.assertEqual(call(host,F.URI_PREFIX+"write",self.valid(),token=t)[0],404)
            self.assertEqual(call(host,F.URI_PREFIX+"run",self.valid(),token="wrong")[0],403)
            for k,v in (("Origin","http://127.0.0.1:99"),("Host","other.invalid"),
                        ("Sec-Fetch-Site","cross-site")):
                self.assertEqual(call(host,F.URI_PREFIX+"run",self.valid(),custom={k:v},token=t)[0],403)
            self.assertEqual(call(host,F.URI_PREFIX+"run",self.valid(),custom={"Content-Type":"text/plain"},token=t)[0],415)
            self.assertEqual(call(host,F.URI_PREFIX+"run",self.valid(),raw=b" "*16385,token=t)[0],413)
            self.assertEqual(call(host,F.URI_PREFIX+"run",raw=b'{"request_nonce":"dup","request_nonce":"dup"}',token=t)[0],400)
            self.assertEqual(call(host,F.URI_PREFIX+"run",raw=b'{"x":NaN}',token=t)[0],400)
            for k,v in (("schema","wrong"),("recipe_id","other"),("profile","other"),
               ("map_id","F8CB"),("cell_index",False),("cell_index",1),
               ("expected_old_raw",38),("new_raw",39),("new_raw",38.0),("request_nonce","x"),
               ("cpu_addr","F8CA"),("scenario",{}),("mode","transport")):
                status,reason=err(call(host,F.URI_PREFIX+"run",dict(self.valid(),**{k:v}),token=t))
                self.assertEqual(status,409,(k,reason))
            status,reason=err(call(host,F.URI_PREFIX+"graph",self.ids(),token=t))
            self.assertEqual((status,reason),(409,"F8CA_STALE_OR_FOREIGN_RUN"))
            query=dict(self.ids(),job_id="f20ajob-"+"1"*32,run_id="f20arun-"+"2"*32)
            self.assertEqual(err(call(host,F.URI_PREFIX+"export",query,token=t)),
                             (409,"F8CA_EXACT_RECIPE_IDS_REQUIRED"))
            self.assertEqual(err(call(host,U.URI_PREFIX+"run",self.valid(),token=t)),
                             (409,"LESSON_EXACT_ALLOWED_REQUEST_REQUIRED"))
            self.assertEqual(err(call(host,F.URI_PREFIX+"release",self.ids(),token=t)),
                             (409,"F8CA_STALE_OR_FOREIGN_RUN"))

    def test_02_authorized_slots_mutually_exclusive_real_handler_spy_no_vm(self):
        class Stub:
            def __init__(self,gate=None):
                self.current=None;self.closes=0;self.gate=gate;self.speed_req=[]
            def close(self):
                self.closes+=1;self.current=None
            def request(self,end,p,retire_other=None):
                if end=="run":
                    if self.gate:self.gate(p)
                    if retire_other:retire_other()
                    self.current=object();self.speed_req.append(p)
                    return {"status":"spy_started_not_a_vm"}
                if self.current is None:raise ValueError("SPY_STALE")
                return {"status":"spy_active_not_a_vm"}
        with hostmod.LocalServer(("127.0.0.1",0),hostmod.Handler) as s:
            s.host="127.0.0.1:"+str(s.server_port);s.token="fake-token"
            s.fresh=Stub();s.lesson=Stub(U.validate_request);s.f8ca=Stub(F.validate_request)
            thread=threading.Thread(target=s.serve_forever,daemon=True);thread.start()
            try:
                sent=lambda path,p:call(s.host,path,p,token=s.token)
                self.assertEqual(sent("/api/mvp03/run",{"synthetic_spy":True})[0],200)
                self.assertIsNotNone(s.fresh.current)
                self.assertEqual(sent(F.URI_PREFIX+"run",dict(self.valid(),new_raw=39))[0],409)
                self.assertIsNotNone(s.fresh.current)
                f20={**U.BASE_REQ,"request_nonce":"2"*32}
                self.assertEqual(sent(U.URI_PREFIX+"run",f20)[0],200)
                self.assertIsNone(s.fresh.current)
                self.assertIsNotNone(s.lesson.current)
                self.assertEqual(sent(F.URI_PREFIX+"run",self.valid())[0],200)
                self.assertIsNone(s.fresh.current)
                self.assertIsNone(s.lesson.current)
                self.assertIsNotNone(s.f8ca.current)
                self.assertEqual(sent(U.URI_PREFIX+"graph",{})[0],409)
                self.assertEqual(sent(U.URI_PREFIX+"run",f20)[0],200)
                self.assertIsNone(s.f8ca.current)
                self.assertIsNotNone(s.lesson.current)
                self.assertEqual(sent(F.URI_PREFIX+"run",self.valid(token="4"*32))[0],200)
                self.assertIsNone(s.lesson.current)
                self.assertEqual(sent("/api/mvp03/run",{"raw_spy":True})[0],200)
                self.assertIsNone(s.f8ca.current)
                self.assertIsNotNone(s.fresh.current)
                self.assertTrue(all(x.closes>=2 for x in (s.fresh,s.lesson,s.f8ca)))
            finally:s.shutdown();thread.join(4)

    def test_03_preaccept_mutated_assets_no_worker_no_eviction(self):
        with tempfile.TemporaryDirectory() as td:
            root=Path(td);assets=root/"assets"
            shutil.copytree(F.ASSETS,assets)
            lesson=F.Lesson(root,args.rom,args.mask,assets)
            copy_file=assets/"archived_control"/"f8c4_access.csv"
            copy_file.write_bytes(copy_file.read_bytes().replace(b"f8ca;37",b"f8cb;37",1))
            clear=[]
            with patch.object(F.subprocess,"Popen",side_effect=AssertionError("unexpected VM invocation")) as proc:
                with self.assertRaisesRegex(ValueError,"PIN_OR_SIZE:f8c4_access.csv"):
                    lesson.run(self.valid(),lambda:clear.append("cleared"))
                self.assertEqual(proc.call_count,0)
                self.assertFalse(clear or lesson.used)

    def test_04_failed_accepted_attempt_burns_nonce_and_cleans_session_no_worker(self):
        with tempfile.TemporaryDirectory() as td:
            root=Path(td)
            lesson=F.Lesson(root,args.rom,args.mask)
            clear=[]
            with patch.object(F.subprocess,"Popen",side_effect=OSError("stub worker was not launched")) as proc:
                with self.assertRaisesRegex(OSError,"not launched"):
                    lesson.run(self.valid(),lambda:clear.append("cleared"))
                self.assertEqual(proc.call_count,1)
                self.assertIsNone(lesson.current)
                self.assertFalse(list(root.iterdir()))
                self.assertEqual(clear,["cleared"])
                with self.assertRaisesRegex(ValueError,"F8CA_REQUEST_REPLAY"):
                    lesson.run(self.valid())
                self.assertEqual(proc.call_count,1)
                with self.assertRaisesRegex(ValueError,"F8CA_STALE"):
                    lesson.request("graph",self.ids())

    def test_05_unchanged_app_files_and_no_actual_transport_surface(self):
        info=json.loads((args.installed/"f8ca_install_receipt.json").read_bytes())
        sha=lambda p:hashlib.sha256((args.installed/p).read_bytes()).hexdigest()
        self.assertEqual(sha("START_RU.html"),info["unchanged_html_sha256"])
        self.assertEqual(sha("f20a_lesson.py"),"fd916af8d4adbc3caa8de0d7e602e12ebceb046023e3cd16914220939f193bce")
        self.assertEqual(sha("fresh_bridge.py"),"2a223eec873f9fb393201a05a0449848e49d4cc0b12b6c153367f212ba11fe32")
        self.assertEqual(sha("rpm_profile.py"),"cfaea468dd3256082a2b69ca684f8d263ccbc118bc436cefd3eb0b193f092763")
        self.assertEqual(info["changed_existing"],["serve.py","SHA256SUMS.txt"])
        self.assertTrue(all(x.startswith("/api/mvp03/f8ca-lesson/") for x in hostmod.F8CA_ROUTES))
        self.assertEqual(tuple(x.rsplit("/",1)[-1] for x in hostmod.F8CA_ROUTES),("run","graph","export","release"))

if __name__=="__main__":
    p=argparse.ArgumentParser()
    for k in ("installed","rom","mask"):p.add_argument("--"+k,type=Path,required=True)
    raw=p.parse_args()
    for k,v in vars(raw).items():setattr(raw,k,v.resolve())
    args=raw
    sys.path.insert(0,str(args.installed))
    import serve as hostmod
    import f20a_lesson as U
    import f8ca_lesson as F
    res=unittest.TextTestRunner(verbosity=2).run(unittest.defaultTestLoader.loadTestsFromTestCase(NoWorkerTest))
    if not res.wasSuccessful():raise SystemExit(1)
