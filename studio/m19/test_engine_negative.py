"""Offline negative checks for current engine route and native source binding."""
import copy,io,json,sys
from email.message import Message
from pathlib import Path
from types import SimpleNamespace
import engine_plan as P
import engine_profile as E
import fresh_bridge as F
import serve

def run(cap,rec,rom,b20):
    files,m=F.read_bundle(cap,rec)
    cfg=F.parse(files["scenario.json"]);term=m["terminal"];plan,edges=P.audit(cfg,files["input_tape.csv"])
    ids={k:rec[k] for k in F.TOKEN_KEYS}
    results={}
    def deny(key,want,f):
        try:f()
        except ValueError as e:
            assert want in str(e),(key,e)
            results[key]=str(e)
        else:raise AssertionError("accepted: "+key)
    deny("wrong_rom","PIN_MISMATCH",lambda:E.qualify(files,cfg,term,ids,b20))
    life="observed/adc_lifecycle.csv";reads="observed/adc_result_reads.csv";speed="observed/speed.csv"
    w=m["native_observations"]["combined_engine"]
    point=w["adc_stages"]["adc2"][1]["first_read"]
    def mutate(role,line,i,v):
        raw=files[role].decode("ascii").splitlines()
        cells=raw[line-1].split(";");assert cells[i]!=str(v)
        cells[i]=str(v);raw[line-1]=";".join(cells)
        return {**files,role:("\n".join(raw)+"\n").encode()}
    deny("wrong_adc_route","SAMPLE_ORIGINAL_ROUTE",
      lambda:E.adc_proof(mutate(life,point["source_line"],2,"da4e"),term,plan))
    deny("wrong_adc_high_read","COMPLETED_HIGH_BYTE",
      lambda:E.adc_proof(mutate(reads,point["high_read"]["source_line"],5,156),term,plan))
    deny("wrong_adc_tape_apply","APPLY_TAPE_JOIN",
      lambda:E.adc_proof(mutate(life,point["apply"]["source_line"],6,3048112),term,plan))
    mixed=w["rpm"]["mixed_sectors"][0];prog=w["original_rom_static"]["rpm"]
    deny("transient_falsely_labeled_steady","NATIVE_PERIOD_WORD",
      lambda:E.speed_proof(mutate(speed,mixed["source_line"],2,10000),term,plan,edges,prog))
    deny("wrong_timer2_anchor","TIMER_TAPE",
      lambda:E.speed_proof(mutate(speed,mixed["source_line"],5,mixed["timer2_raw"]+1),term,plan,edges,prog))
    altered={**files,P.MEMBER:files[P.MEMBER].replace(ids["run_id"].encode(),b"run-"+b"0"*32)}
    deny("projection_foreign_identity","PROJECTION_RECONSTRUCTION",lambda:F.analyze(altered,ids,rom=rom))
    no_close=lambda:(_ for _ in ()).throw(AssertionError("invalid request retired an active capture"))
    f=object.__new__(F.FreshBridge);f.current=object();f.engine_nonces={cfg["request_nonce"]};f.close=no_close
    deny("replayed_bound_client_nonce_no_retire","NONCE_ALREADY_USED",lambda:f.run(cfg))
    x=copy.deepcopy(cfg);x["forged_file"]="/not-an-input";deny("bad_grouped_request_no_retire","PLAN_KEYS",lambda:f.run(x))
    def attempt(body):
        h=object.__new__(serve.Handler);h.path='/api/mvp03/run'
        h.local=lambda:True;replies=[]
        h.fail=lambda status,text:replies.append((status,text))
        h.server=SimpleNamespace(host="127.0.0.1:8765",token='t'*43,fresh=f,
             lesson=SimpleNamespace(close=no_close),f8ca=SimpleNamespace(close=no_close),f13a=SimpleNamespace(close=no_close))
        h.headers=Message();data=F.canonical(body)
        for k,v in (("Content-Type","application/json"),("Content-Length",str(len(data))),
                    ("Origin","http://"+h.server.host),("X-Bench-Token",h.server.token),("Sec-Fetch-Site","same-origin")):
            h.headers[k]=v
        h.rfile=io.BytesIO(data);h.do_POST()
        assert len(replies)==1 and replies[0][0]==409,replies
        return replies[0][1]
    old=f.current
    results["host_replay_before_other_modes_retire"]=attempt(cfg)
    results["host_invalid_plan_before_other_modes_retire"]=attempt(x)
    assert "NONCE_ALREADY_USED" in results["host_replay_before_other_modes_retire"]
    assert "PLAN_KEYS" in results["host_invalid_plan_before_other_modes_retire"] and old is f.current
    cur=object.__new__(F.Capture);cur.proof=term;cur.ids=ids
    deny("window_without_qualified_projection","PROJECTION_NOT_QUALIFIED",lambda:cur.window(0,term["terminal_tick"],P.SERIES,2000))
    cur.engine_projection=files[P.MEMBER];cur.receipt=rec
    deny("window_wrong_range","PROJECTION_EXACT_BOUNDARY",lambda:cur.window(1,term["terminal_tick"],P.SERIES,2000))
    deny("window_wrong_receipt","STALE_OR_FOREIGN_RUN",lambda:cur.check({**ids,"run_id":"run-"+"0"*32}))
    assert cur.window(0,term["terminal_tick"],P.SERIES,2000)["projection_sha256"]==w["projection"]["sha256"]
    return {"status":"PASS","native_worker_runs":0,"socket_connection":False,"archive_source":rec["export_sha256"],"negative_tests":results}

if __name__=="__main__":
    archive,receipt,rom,wrong=map(Path,sys.argv[1:])
    print(json.dumps(run(archive,F.parse(receipt.read_bytes()),rom,wrong),sort_keys=True,indent=2))

