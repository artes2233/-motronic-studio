"""Installed HTTP, pin and shared-slot refusal checks. Zero real worker executions."""
import argparse,contextlib,http.client,json,re,selectors,shutil,subprocess,sys,tempfile,threading,unittest
from pathlib import Path
from unittest.mock import patch
from urllib.parse import urlparse

def request(host,token,path,data=None,raw=None,headers=None,method="POST"):
    base={"Host":host,"Origin":"http://"+host,"X-Bench-Token":token,
          "Content-Type":"application/json","Sec-Fetch-Site":"same-origin"}
    base.update(headers or {})
    if raw is None and data is not None:raw=json.dumps(data,separators=(",",":")).encode()
    c=http.client.HTTPConnection(host,timeout=4)
    try:
        c.request(method,path,headers=base,body=raw)
        r=c.getresponse();return r.status,dict(r.getheaders()),r.read()
    finally:c.close()

@contextlib.contextmanager
def installed_host():
    args0=[sys.executable,"-B",str(args.installed/"serve.py"),"--port","0","--rom",str(args.rom),"--mask",str(args.mask)]
    with subprocess.Popen(args0,stdout=subprocess.PIPE,stderr=subprocess.PIPE,text=True) as p:
        try:
            with selectors.DefaultSelector() as s:
                s.register(p.stdout,selectors.EVENT_READ)
                if not s.select(5):raise RuntimeError("server startup timeout")
                home=p.stdout.readline().strip()
            if not home.startswith("http://127.0.0.1:"):
                raise RuntimeError(p.stderr.read())
            host=urlparse(home).netloc
            status,h,b=request(host,"no-token","/",method="GET")
            assert status==200 and "connect-src 'self'" in h["Content-Security-Policy"]
            z=re.search('<meta name="m405-local-token" content="([A-Za-z0-9_-]+)"',b.decode())
            assert z is not None
            yield host,z.group(1)
        finally:
            if p.poll() is None:p.terminate()
            p.wait(timeout=4)

class Tests(unittest.TestCase):
    def f_req(self):
        return {**F.BASE_REQ,"request_nonce":"0123456789abcdef0123456789abcdef"}
    def f_ids(self):
        return {"job_id":"f13ajob-"+"1"*32,"run_id":"f13arun-"+"2"*32,"launcher_nonce":"3"*48}
    def test_01_actual_installed_http_denials_only(self):
        with installed_host() as (h,t):
            def post(route,data=None,**kw):
                return request(h,t,F.URI_PREFIX+route,data,**kw)[0]
            q=self.f_req()
            self.assertEqual(post("run",q,method="GET"),404)
            self.assertEqual(post("write",q),404)
            for hdr,val in (
                ("X-Bench-Token","bad"),("Host","foreign.invalid"),("Origin","http://localhost:9"),
                ("Sec-Fetch-Site","cross-site"),
            ):
                self.assertEqual(post("run",q,headers={hdr:val}),403)
            self.assertEqual(post("run",q,headers={"Content-Type":"text/plain"}),415)
            self.assertEqual(post("run",raw=b" "*16385),413)
            self.assertEqual(post("run",raw=b'{"request_nonce":"a","request_nonce":"b"}'),400)
            self.assertEqual(post("run",raw=b'{"new_raw":NaN}'),400)
            for k,v in (("map_id","F0DA"),("recipe_id","F8CA_C9_3_READ_VIEW_V1"),("profile","CFAF"),
                        ("row_index",3),("column_index",7),("expected_old_raw",130),("new_raw",131),
                        ("new_raw",130.0),("cpu_addr","F13A"),("asset",{}),("request_nonce","bad")):
                self.assertEqual(post("run",dict(q,**{k:v})),409,(k,v))
            self.assertEqual(post("graph",self.f_ids()),409)
            self.assertEqual(post("release",dict(self.f_ids(),run_id="f8carun-"+"0"*32)),409)
            self.assertEqual(request(h,t,FC.URI_PREFIX+"run",q)[0],409)
            self.assertEqual(request(h,t,F20.URI_PREFIX+"run",q)[0],409)
    def test_02_exact_shared_handler_all_four_slots_with_spies(self):
        class Slot:
            def __init__(self,gate=None):
                self.current=None;self.closed=0;self.gate=gate
            def close(self):
                self.current=None;self.closed+=1
            def request(self,end,p,retire_other=None):
                if end=="run":
                    if self.gate:self.gate(p)
                    if retire_other:retire_other()
                    self.current=object()
                if self.current is None:raise ValueError("SPY_STALE")
                return {"status":"SPY_ONLY_NO_WORKER"}
        with S.LocalServer(("127.0.0.1",0),S.Handler) as s:
            s.host="127.0.0.1:"+str(s.server_port);s.token="test-only-localhost"
            s.fresh=Slot();s.lesson=Slot(F20.validate_request);s.f8ca=Slot(FC.validate_request);s.f13a=Slot(F.validate_request)
            thread=threading.Thread(target=s.serve_forever,daemon=True);thread.start()
            objs=(s.fresh,s.lesson,s.f8ca,s.f13a)
            routes=("/api/mvp03/run",F20.URI_PREFIX+"run",FC.URI_PREFIX+"run",F.URI_PREFIX+"run")
            payload=({},dict(F20.BASE_REQ,request_nonce="1"*32),dict(FC.BASE_REQ,request_nonce="2"*32),self.f_req())
            try:
                for i in (0,3,1,3,2,3,0):
                    before=tuple(v.current is not None for v in objs)
                    err=request(s.host,s.token,routes[-1],dict(self.f_req(),new_raw=131))[0]
                    self.assertEqual(err,409)
                    self.assertEqual(before,tuple(v.current is not None for v in objs))
                    n=request(s.host,s.token,routes[i],payload[i])[0]
                    self.assertEqual(n,200)
                    self.assertEqual([v.current is not None for v in objs],[j==i for j in range(4)])
            finally:s.shutdown();thread.join(4)
    def test_03_both_exact_tape_limits_pass_before_and_after_simulated_process(self):
        class Simulator:
            def __init__(self,argv,*a,**k):
                self.pid=2222
                self.stage_path=Path(argv[4])
            def __enter__(self):return self
            def __exit__(self,*a):return False
            def wait(self,timeout):
                self.stage_path.mkdir()
                # No support to fabricate a successful capture. Stop only AFTER stage source recheck.
                return 0
        with tempfile.TemporaryDirectory() as td:
            root=Path(td);q=F.Lesson(root,args.rom,args.mask)
            self.assertEqual(len(q.source.tape),98573)
            q.ensure_inputs()
            with patch.object(F.subprocess,"Popen",side_effect=Simulator) as p:
                with self.assertRaisesRegex(ValueError,"F13A_NATIVE_FILE_TYPES_OR_ROLES"):
                    q.run(self.f_req())
                self.assertEqual(p.call_count,1)
                with self.assertRaisesRegex(ValueError,"F13A_REQUEST_REPLAY"):
                    q.run(self.f_req())
                self.assertEqual(p.call_count,1)
            self.assertFalse(list(root.iterdir()))
            self.assertIsNone(q.current)
    def test_04_changed_long_tape_rejected_before_slot_eviction(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d);assets=root/"assets";shutil.copytree(F.ASSETS,assets)
            q=F.Lesson(root,args.rom,args.mask,assets)
            tape=assets/"input_tape.csv";tape.write_bytes(tape.read_bytes()+b"X")
            retired=[]
            with patch.object(F.subprocess,"Popen",side_effect=AssertionError("unexpected launch")) as proc:
                with self.assertRaisesRegex(ValueError,"PIN_OR_SIZE:input_tape.csv"):
                    q.run(self.f_req(),lambda:retired.append(True))
                self.assertEqual(proc.call_count,0)
            self.assertFalse(retired or q.used)
    def test_05_base_stays_pinned_and_exact_route_only(self):
        r=json.loads((args.installed/"f13a_install_receipt.json").read_bytes())
        self.assertEqual(F.sha((args.installed/"START_RU.html").read_bytes()),r["unchanged_html_sha256"])
        self.assertEqual(F.sha((args.installed/"f8ca_lesson.py").read_bytes()),
                         "8dba3e61b9d6d744e7afd783ee3d2a32d827a1d3534fa60608b8a17be50d16b7")
        self.assertEqual(r["changed_existing"],["serve.py","SHA256SUMS.txt"])
        self.assertEqual(tuple(x.rsplit("/",1)[-1] for x in S.F13A_ROUTES),("run","graph","export","release"))

if __name__=="__main__":
    p=argparse.ArgumentParser()
    for k in ("installed","rom","mask"):p.add_argument("--"+k,type=Path,required=True)
    args=p.parse_args()
    for k,v in vars(args).items():setattr(args,k,v.resolve())
    sys.path.insert(0,str(args.installed))
    import serve as S
    import f20a_lesson as F20
    import f8ca_lesson as FC
    import f13a_lesson as F
    run=unittest.TextTestRunner(verbosity=2).run(unittest.defaultTestLoader.loadTestsFromTestCase(Tests))
    if not run.wasSuccessful():raise SystemExit(1)
