#!/usr/bin/env python3
"""Start the real Python HTTP host, but make only denials; check zero worker child PIDs."""
import argparse,http.client,json,re,select,signal,subprocess,sys
from pathlib import Path
def one(app,rom,mask,paused):
    # In this isolated smoke host, built-in audit makes any attempted child spawn
    # observable and refuses it even if the environment hides /proc children.
    wrapper=(
        "import runpy,sys\n"
        "def guard(event,args):\n"
        " if event in ('subprocess.Popen','os.posix_spawn','os.system','os.fork','os.forkpty'):\n"
        "  print('UNEXPECTED_WORKER_SPAWN',file=sys.stderr,flush=True)\n"
        "  raise RuntimeError('no worker allowed during malformed-request smoke')\n"
        "sys.addaudithook(guard)\nsys.argv=sys.argv[1:]\nrunpy.run_path(sys.argv[0],run_name='__main__')\n"
    )
    cmd=[sys.executable,"-B","-c",wrapper,str(app/"serve.py"),"--rom",str(rom),"--mask",str(mask),"--port","0"]
    if paused:cmd.append("--paused-lab")
    p=subprocess.Popen(cmd,stdout=subprocess.PIPE,stderr=subprocess.PIPE,text=True,cwd=app)
    port=None
    try:
        assert select.select([p.stdout],[],[],4)[0],"loopback host not ready"
        line=p.stdout.readline().strip()
        m=re.fullmatch(r"http://127\.0\.0\.1:(\d+)[/]",line)
        assert m,line
        port=int(m[1])
        def call(method,path,body=None,headers=None):
            c=http.client.HTTPConnection("127.0.0.1",port,timeout=3)
            try:
                c.request(method,path,body=body,headers=headers or {})
                r=c.getresponse();return r.status,r.read(),r.getheader("Content-Security-Policy")
            finally:c.close()
        rc,page,csp=call("GET","/")
        assert rc==200 and csp and "connect-src 'self'" in csp
        tok=re.search(rb'<meta name="m405-local-token" content="([0-9A-Za-z_-]+)">',page)[1].decode()
        assert len(tok)>30 and b"NAME_LOCAL_TOKEN_VALUE" not in page
        h={"Origin":f"http://127.0.0.1:{port}","X-Bench-Token":tok,"Content-Type":"application/json"}
        rc,body,_=call("POST","/api/mvp03/f482-lesson/run",b'{"bad":"not the fixed recipe"}',h)
        assert rc==409 and json.loads(body)["error"]=="F482_EXACT_RECIPE_REQUIRED"
        if paused:
            rc,body,_=call("POST","/api/mvp03/live-adc/status",b"{}",h)
            assert rc==409 and json.loads(body)["error"]=="PAUSE_NO_ACTIVE_SESSION"
    finally:
        if p.poll() is None:p.send_signal(signal.SIGTERM)
        out,err=p.communicate(timeout=5)
        assert p.returncode==0 and "UNEXPECTED_WORKER_SPAWN" not in err,err
    print(("PAUSED" if paused else "STABLE")+" exact loopback host: denied invalid F482; no child processes")
if __name__=="__main__":
    a=argparse.ArgumentParser()
    for n in ("stable","paused","rom","mask"):a.add_argument("--"+n,type=Path,required=True)
    x=a.parse_args()
    one(x.stable.resolve(),x.rom.resolve(),x.mask.resolve(),False)
    one(x.paused.resolve(),x.rom.resolve(),x.mask.resolve(),True)
