#!/usr/bin/env python3
"""Actual production merged localhost route test: exactly one native treatment process."""
from pathlib import Path
import argparse, hashlib, http.client, io, json, re, subprocess, sys, tempfile, zipfile

def main():
    p=argparse.ArgumentParser(description=__doc__)
    for k in ("installed","rom","mask","proof"):p.add_argument("--"+k,required=True,type=Path)
    a=p.parse_args();home=a.installed.resolve()
    sys.path.insert(0,str(home));import f20a_lesson as l
    outs=a.proof
    orig_html=(home/"START_RU.html").read_bytes()
    assert l.sha(orig_html)=="d5225fd0754adece20ae2722fd629d6ad1f4638e30c79ed60e01012f3891532b"
    pin_before=(l.sha(a.rom.read_bytes()),l.sha(a.mask.read_bytes()))
    # Accepted merged launcher is the endpoint under test. No direct VM start.
    with tempfile.TemporaryFile() as err:
        with subprocess.Popen([sys.executable,"-B",str(home/"serve_with_f20a_lesson.py"),"--rom",str(a.rom.resolve()),
                "--mask",str(a.mask.resolve()),"--port","0"],stdout=subprocess.PIPE,stderr=err,text=True) as server:
            try:
                line=server.stdout.readline().strip()
                if not re.fullmatch(r"http://127\.0\.0\.1:\d+/",line):
                    err.seek(0);raise ValueError(err.read())
                port=int(line.rsplit(":",1)[1][:-1]);host="127.0.0.1:"+str(port);origin="http://"+host
                def request(method,path,body=None,headers=None):
                    with_conn=http.client.HTTPConnection("127.0.0.1",port,timeout=20)
                    try:
                        with_conn.request(method,path,body,headers or {})
                        r=with_conn.getresponse()
                        return r.status,dict(r.getheaders()),r.read(9*1024*1024)
                    finally:with_conn.close()
                code,hs,html=request("GET","/")
                assert code==200 and b"connect-src 'self'" in hs["Content-Security-Policy"].encode()
                token=re.search(rb'm405-local-token" content="([A-Za-z0-9_-]{43})"',html).group(1).decode()
                nonce=re.search(rb'<script nonce="([A-Za-z0-9_-]{32})">',html).group(1)
                reverse=html.replace(b' nonce="'+nonce+b'"',b'').replace(token.encode(),b'NAME_LOCAL_TOKEN_VALUE')
                assert reverse==orig_html
                common={"Origin":origin,"X-Bench-Token":token,"Content-Type":"application/json",
                        "Sec-Fetch-Site":"same-origin"}
                api="/api/mvp03/f20a-lesson/"
                def post(endpoint,x,over=None,raw=False):
                    headers={**common,**(over or {})}
                    return request("POST",api+endpoint,x if raw else l.canon(x),headers)
                def obj(response,want=200):
                    assert response[0]==want,(response[0],response[2][:300],want)
                    return l.parse(response[2])
                req={**l.BASE_REQ,"request_nonce":"f207c55b2e3e44ee96fce04ff20a0001"}
                outcomes=[]
                def rejection(label,response,status,code=None):
                    o=obj(response,status)
                    if code:assert o["error"]==code,(label,o)
                    outcomes.append({"case":label,"status":status,"error":o["error"]})
                rejection("no token",post("run",req,{"X-Bench-Token":"missing"}),403)
                rejection("foreign Origin",post("run",req,{"Origin":"http://invalid.invalid"}),403)
                rejection("cross origin Sec-Fetch-Site",post("run",req,{"Sec-Fetch-Site":"cross-site"}),403)
                rejection("wrong old RAW",post("run",{**req,"expected_old_raw":84}),409,"LESSON_EXACT_ALLOWED_REQUEST_REQUIRED")
                rejection("wrong new RAW",post("run",{**req,"new_raw":87}),409,"LESSON_EXACT_ALLOWED_REQUEST_REQUIRED")
                rejection("wrong map coordinate",post("run",{**req,"column_index":4}),409,"LESSON_EXACT_ALLOWED_REQUEST_REQUIRED")
                rejection("caller address not supported",post("run",{**req,"address":"F22C"}),409,"LESSON_EXACT_ALLOWED_REQUEST_REQUIRED")
                rejection("caller scenario not supported",post("run",{**req,"scenario":{}}),409,"LESSON_EXACT_ALLOWED_REQUEST_REQUIRED")
                rejection("caller path not supported",post("run",{**req,"worker":"observer"}),409,"LESSON_EXACT_ALLOWED_REQUEST_REQUIRED")
                rejection("wrong profile",post("run",{**req,"profile":"SYNTHETIC"}),409,"LESSON_EXACT_ALLOWED_REQUEST_REQUIRED")
                rejection("float RAW",post("run",{**req,"new_raw":86.0}),409,"LESSON_EXACT_ALLOWED_REQUEST_REQUIRED")
                rejection("duplicate RAW key",post("run",l.canon(req).replace(b'"new_raw":86',b'"new_raw":86,"new_raw":86'),raw=True),400)
                rejection("missing nonce",post("run",{k:v for k,v in req.items() if k!="request_nonce"}),409)
                # This is the one and only valid native run in this test.
                run=obj(post("run",req))
                assert run["mode"]==l.MODE and run["schema"]==l.REC_SCHEMA
                ids={k:run[k] for k in l.ID_PINS}
                receipt={k:run[k] for k in ("schema","mode","profile",*ids,"request_nonce","manifest_sha256","graph_sha256","export_sha256")}
                m=run["manifest"];assert l.canon(m).decode()==run["manifest_canonical"] and l.sha(l.canon(m))==receipt["manifest_sha256"]
                assert m["process"]["pid"]>0 and m["process"]["exit"]==0
                assert m["control_origin"]==l.OLD_MODE and m["transport"]=="NONE" and m["whole_state_rollback"] is False
                assert m["terminal"]["terminal_tick"]==8164550 and m["terminal"]["overshoot_ticks"]==11
                assert m["terminal"]["input_events"]==3542 and m["terminal"]["observer_events"]==32978
                rejection("same nonce cannot duplicate native run",post("run",req),409,"LESSON_REQUEST_REPLAY")
                rejection("wrong query IDs",post("graph",{**ids,"run_id":"f20arun-"+"0"*32}),409,"LESSON_STALE_OR_FOREIGN_RUN")
                rejection("graph arbitrary time budget rejected",post("graph",{**ids,"max_points":400}),409,"LESSON_EXACT_IDS_REQUIRED")
                rejection("stock run token can't read lesson",
                    request("POST","/api/mvp03/event",l.canon({**ids,"seq":1}),common),409)
                go=obj(post("graph",ids));gb=go["graph_canonical"].encode();g=l.parse(gb)
                assert l.sha(gb)==receipt["graph_sha256"] and all(go[k]==v for k,v in receipt.items())
                assert [node["role"] for node in g["lanes"]]==[l.OLD_MODE,l.MODE] and g["lanes"][0]["lane_id"]!=ids["run_id"]
                assert g["lanes"][0]["markers"]==[] and g["lanes"][1]["role"]==l.MODE
                before,after=g["lanes"]
                assert [n["raw"] for n in before["series"]["q8"]]==[22456,22456]
                assert [n["raw"] for n in after["series"]["q8"]]==[22688,22456]
                assert [n["raw"] for n in before["series"]["cell"]]==[85,85,85,85]
                assert [n["raw"] for n in after["series"]["cell"]]==[86,86,85,85]
                assert after["series"]["r8c"][0]["raw"]==519
                assert [(n["role"],n["cycle"],n["before_raw"],n["after_raw"],n["rom_delta_bytes"]) for n in after["markers"]]==[
                    ("APPLY_PRIVATE_VM",2907092,85,86,1),("RESTORE_PRIVATE_VM",2908758,86,85,0)]
                response=post("export",ids);assert response[0]==200 and response[1]["Content-Type"]=="application/zip"
                data=response[2]
                assert l.sha(data)==receipt["export_sha256"]
                with zipfile.ZipFile(io.BytesIO(data)) as z:
                    assert not any(re.search(r"\.(bin|hex|elf|exe|dump)$",n,re.I) for n in z.namelist())
                    assert z.read("graph.json")==gb
                    for ln in after["series"].values():
                        for point in ln+after["markers"]:
                            source=z.read(point["source_member"]);assert l.sha(source)==point["source_sha256"]
                            raw=source.decode("ascii").splitlines()[point["source_line"]-1].split(";")
                            head=source.decode("ascii").splitlines()[0].split(";")
                            assert dict(zip(head,raw))==point["native_row"]
                outs.mkdir(exist_ok=False)
                for name,b in (("capture.zip",data),("launcher_receipt.json",l.canon(receipt)),("graph.json",gb),
                               ("request_response.json",l.canon(run)),("route_negatives.json",l.canon(outcomes)),
                               ("exact_request.json",l.canon(req))):
                    l.write(outs/name,b)
                assert obj(post("release",ids))["status"]=="released"
                rejection("past job after release",post("export",ids),409,"LESSON_STALE_OR_FOREIGN_RUN")
                rejection("replay after release cannot start",post("run",req),409,"LESSON_REQUEST_REPLAY")
                verify=l.verify_bundle(outs/"capture.zip",receipt,a.rom,a.mask,home/"f20a_material")
                assert verify["new_run"] is False and verify["status"]=="VERIFIED_HOST_F20A_LESSON_ARCHIVE_REOPENED"
                l.write(outs/"verified_reopen.json",l.canon(verify))
                l.write(outs/"route_negatives_all.json",l.canon(outcomes))
                assert (l.sha(a.rom.read_bytes()),l.sha(a.mask.read_bytes()))==pin_before
                print("PASS exact merged page; one allowed request -> one actual bounded F20A treatment process")
                print("PASS same-source graph rows, apply/restore, detached export SHA, clean archive re-verification")
                print("PASS",len(outcomes),"invalid local cases; no extra native runs")
                print("Treat export SHA256",receipt["export_sha256"])
                print("Graph SHA256",receipt["graph_sha256"])
            finally:
                server.terminate()
                try:server.wait(timeout=10)
                except subprocess.TimeoutExpired:server.kill();server.wait()
if __name__=="__main__":main()

