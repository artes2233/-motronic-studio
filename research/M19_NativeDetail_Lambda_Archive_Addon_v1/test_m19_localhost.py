"""Read-only integration of the M19 NativeDetail patch. Child host cannot spawn any VM."""
from pathlib import Path
import argparse
from copy import deepcopy
import json
import os
import select
import subprocess
import sys
import zipfile
import io
import install_m19_sandbox as m

def make_mutant(real):
    """A same-length, internally rehashed release transplant from ADC6=400 to case ADC6=777."""
    with zipfile.ZipFile(io.BytesIO(real)) as z:
        f={n:z.read(n) for n in z.namelist()}
    r=json.loads(f["replay.json"])
    a,b,_=r["native_readonly_samples"]
    assert a["raw10"]==400 and b["raw10"]==777 and a["source"]["case"]!=b["source"]["case"]
    imp=deepcopy(a)
    imp["source"]["case"]=b["source"]["case"]
    imp["source"]["epoch"]=b["source"]["epoch"]
    imp["native_and_wire_join"]["claimed_reassociated_case"]=b["source"]["case"]
    r["native_readonly_samples"][1]=imp
    f["replay.json"]=m.pretty(r)
    f["SHA256SUMS.txt"]="".join(f"{m.sha(b)}  {n}\n" for n,b in sorted(f.items()) if n!="SHA256SUMS.txt").encode("ascii")
    def wrap(pad):
        out=io.BytesIO()
        with zipfile.ZipFile(out,"w",compression=zipfile.ZIP_DEFLATED,compresslevel=9) as z:
            for p,data in sorted(f.items()):
                i=zipfile.ZipInfo(p,date_time=(1980,1,1,0,0,0));i.external_attr=0o100644<<16
                z.writestr(i,data,compress_type=zipfile.ZIP_DEFLATED,compresslevel=9)
            z.comment=b"#"*pad
        return out.getvalue()
    room=len(real)-len(wrap(0))
    assert 0<=room<=65535,room
    forged=wrap(room)
    assert len(forged)==len(real) and m.sha(forged)!=m.M17_SHA
    data,_=m.read_zip(forged,n=12,maxmember=250000,maxall=330000)
    m.sums(data)  # proves rejection is external identity, not an internally broken ZIP
    recovered=json.loads(data["replay.json"])["native_readonly_samples"][1]
    assert (recovered["source"]["case"],recovered["raw10"],recovered["source"]["reply_hex"])==(
        "a0_400_b25",400,"050ffb019003")
    return forged

GUARD="""
import runpy,sys
def guard(event,args):
    if event in {'subprocess.Popen','os.posix_spawn','os.system','os.exec','os.spawn'}:
        raise PermissionError('M19_NO_WORKER_MAY_SPAWN')
sys.addaudithook(guard)
sys.path.insert(0,'.')
sys.argv=sys.argv[1:]
runpy.run_path(sys.argv[0],run_name='__main__')
"""

def main():
    ap=argparse.ArgumentParser(description=__doc__)
    for n in ("m16","m17","app","meta","rom","mask"):
        ap.add_argument("--"+n,type=Path,required=True)
    a=ap.parse_args()
    app=a.app.absolute();meta=a.meta.absolute()
    receipt=json.loads((meta/"install_receipt.json").read_bytes())
    assert receipt["base_zip_sha256"]==m.BASE_SHA and receipt["source_m17_release_sha256"]==m.M17_SHA
    r=m.pin(a.m17,m.M17_SIZE,m.M17_SHA,"M17_SHA")
    src,_=m.read_zip(m.pin(a.m16,m.BASE_SIZE,m.BASE_SHA,"M16_SHA"),n=239,maxmember=2400000,maxall=11000000)
    installed={p.relative_to(app).as_posix():p.read_bytes() for p in app.rglob("*") if p.is_file()}
    assert set(installed)==set(src) and len(installed)==239
    assert sorted(n for n in installed if installed[n]!=src[n])==["SHA256SUMS.txt","START_RU.html","serve.py"]
    assert m.sha(installed["START_RU.html"])==receipt["new_html_sha256"]
    assert m.sha(installed["serve.py"])==receipt["new_host_sha256"]
    assert installed["serve.py"].replace(receipt["new_html_sha256"].encode("ascii"),m.BASE_HTML_SHA.encode("ascii"),1)==src["serve.py"]
    m.sums(installed)
    data,_=m.read_zip(r,n=12,maxmember=250000,maxall=330000)
    with __import__("tempfile").TemporaryDirectory(prefix="m19-localhost-fixtures-") as d:
        p=Path(d);raw=p/m.M17_RAW_NAME;raw.write_bytes(data[m.M17_RAW_NAME])
        forged=p/"M19_TEST_ONLY_REHASHED_TRANSPLANT.zip"
        forged.write_bytes(make_mutant(r))
        try:
            m.m17_verified_view(forged)
        except ValueError as e:
            assert str(e)=="M17_RELEASE_EXTERNAL_SHA"
        else:raise AssertionError("canonical rehashed transcript accepted")
        env=os.environ.copy();env["PYTHONDONTWRITEBYTECODE"]="1"
        with subprocess.Popen([sys.executable,"-B","-c",GUARD,str(app/"serve.py"),"--paused-lab",
                               "--rom",str(a.rom.absolute()),"--mask",str(a.mask.absolute()),"--port","0"],
                              cwd=app,env=env,stdout=subprocess.PIPE,stderr=subprocess.PIPE,text=True) as host:
            try:
                assert select.select([host.stdout],[],[],10)[0],"local server start timeout"
                url=host.stdout.readline().strip()
                assert url.startswith("http://127.0.0.1:") and url.endswith("/"),url
                run=subprocess.run(["node",str(Path(__file__).with_name("test_m19_native.cjs").absolute()),
                                    str(app),url,str(a.m17.absolute()),str(raw),str(forged),
                                    str(meta/"install_receipt.json")],timeout=25,capture_output=True)
                if run.returncode:raise AssertionError(run.stderr.decode())
                assert run.stderr==b"",run.stderr
                result=json.loads(run.stdout)
                assert result["status"]=="PASS" and len(result["verified_existing_archival_cases"])==3
            finally:
                host.terminate()
                sout,serr=host.communicate(timeout=5)
            assert host.returncode==0 and not serr,(host.returncode,sout,serr)
        result.update({"runtime_roles_exactly_unchanged":236,"modified_runtime_roles":receipt["only_members_changed"],
                       "forged_internal_manifest_verified_then_denied_at_external_SHA":True,
                       "host_subprocess_guard_enabled":True,"host_no_worker_rejections_detected":True})
        (meta/"accepted_ui_evidence.json").write_bytes(m.pretty(result))
        print(m.pretty(result).decode("ascii"),end="")

if __name__=="__main__":
    main()
