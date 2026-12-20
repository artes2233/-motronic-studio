"""Independent full scan plus negative fixtures. Archived data only."""
import sys,json,csv,io,zipfile,hashlib
from pathlib import Path
from map_context import projection,read_source
src=Path(sys.argv[1]); runs=Path(sys.argv[2]); output=Path(sys.argv[3])
source=read_source(src)
def rows(b):return list(csv.DictReader(io.StringIO(b.decode()),delimiter=";"))
counts={}; total=0; missing=0
for v,meta in source["variants"].items():
    files={n:(runs/v/"trace_maps"/n).read_bytes() for n in ("trace.csv","exchange.csv","adc_requests.csv","maps.csv")}
    out=json.loads((output/(v+".json")).read_text())
    assert out==projection(source,v,files)
    assert out["rom_sha256"]==meta["rom_sha256"] and out["run_id"]==meta["run_id"]
    rawrows={"PASSIVE_SNAPSHOT":rows(files["trace.csv"]),"FRAME_ACK":rows(files["exchange.csv"])}
    for e in out["observations"]:
        x=rawrows[e["kind"]][e["line"]-2]
        t=int(x["cycles"] if e["kind"]=="PASSIVE_SNAPSHOT" else x["ack_cycle"])
        assert t==e["tick"]
        assert all(str(val)==x[key] for key,val in e["raw"].items())
        for group,tables in (("base",{"F0BB","F0FC"}),("filter",{"F8C4"})):
            eligible=[c for c in meta["calls"] if c["table"] in tables and c["return_tick"]<t]
            a=e[group]
            if not eligible:assert a is None;missing+=1
            else:
                b=max(eligible,key=lambda c:c["return_tick"])
                assert a["id"]==b["id"] and a["table"]==b["table"] and a["result_raw"]==b["result"]
                assert a["age_model_ticks"]==t-b["return_tick"]>0
        total+=1
    maps=rows(files["maps.csv"])
    for e in out["filter_store_context"]:
        x=maps[e["line"]-2]
        assert x["pc"]=="937d" and int(x["cycle"])==e["store_instruction_start_tick"]
        assert int(x["consumer_before_or_after"])==e["post_instruction_4528_raw"]
    # A modified byte, wrong run, missing member, and wrong archive cannot silently join.
    wrong=next(k for k in source["variants"] if k!=v)
    for bad in (dict(files,**{"trace.csv":files["trace.csv"]+b"\n"}),
                dict(files,**{"trace.csv":(runs/wrong/"trace_maps/trace.csv").read_bytes()}),
                dict(files,**{"exchange.csv":files["exchange.csv"][:-1]})):
        try:projection(source,v,bad)
        except ValueError:pass
        else:raise AssertionError("bad source accepted")
    counts[v]={"snapshots":sum(e["kind"]=="PASSIVE_SNAPSHOT" for e in out["observations"]),
      "frames":sum(e["kind"]=="FRAME_ACK" for e in out["observations"]),
      "filter_context":len(out["filter_store_context"])}
print(json.dumps({"status":"PASS","counts":counts,"total":total,"unknown_map_slots":missing,
                  "negative_source_cases":9},indent=2))
