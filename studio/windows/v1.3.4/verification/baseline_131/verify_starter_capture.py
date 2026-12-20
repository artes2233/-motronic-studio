"""Offline verification of a recorded 1.3.1 starter run. Never starts a VM."""
import csv
import json
import sys
import collections
from pathlib import Path

def verify(root):
    def csv_cap(name):
        with (root / name).open(encoding="utf-8", newline="") as stream:
            return list(csv.DictReader(stream))
    events = [json.loads(x) for x in (root / "events.jsonl").read_text(encoding="utf-8").splitlines()]
    model = csv_cap("model.csv")
    live = csv_cap("live.csv")
    wire = csv_cap("native-wire.csv")
    lines = (root / "native.log").read_text(encoding="utf-8").splitlines()
    start = events[0]
    identity = start["run_id"]
    assert start["event"] == "STARTING" and start["virtual_only"] is True
    assert start["profile_rom"] == "57302f5be00760fae50a1a4e033a19ba7206b0709201f44d5e21f086f4536822"
    assert start["profile_mask"] == "5923ed1baf97bf52dcd9b01f62e9414239412af846ad310ae63c539a473e61b8"
    assert all(e["event_seq"] == i and e["worker_pid"] == start["worker_pid"] for i,e in enumerate(events))
    assert all(e["run_id"] == identity for streams in (events,model,wire,live) for e in streams)
    assert all(int(a["host_elapsed_ns"]) <= int(b["host_elapsed_ns"]) for a,b in zip(events,events[1:]))
    counter = collections.Counter(e["event"] for e in events)
    assert counter["POWERED"] == counter["POWER_OFF"] == 1 and not counter["UNKNOWN"]
    assert counter["EPOCH_OPEN"] == counter["IDENTITY"] == counter["EPOCH_END"] == 2
    assert events[-1]["event"] == "POWER_OFF" and events[-1]["actual_readings_available"] is False
    points = [e for e in events if e["event"] == "POINT"]
    assert len(points) == len(live) == 142 and [p["slot"] for p in points] == list(range(142))
    for epoch in (1,2):
        ew = [e for e in events if e.get("epoch") == epoch]
        assert [e["event"] for e in ew[:2]] == ["EPOCH_OPEN","IDENTITY"]
        z=ew[1]
        idx=z["native_wire_line"]-2
        fid = wire[idx-13:idx+1]
        assert len(fid) == 14 and all(int(k["epoch"]) == epoch for k in fid)
        raw = bytes(int(k["ecu_byte"]) for k in fid)
        assert raw == bytes([13,1,246]) + b"5040021620" + bytes([3]) and z["identity"] == "5040021620"
        assert int(fid[-1]["tick"]) == z["native_model_tick"]
        assert ew[-1]["event"] == "EPOCH_END" and ew[-1]["cpu_reset"] == 0 and ew[-1]["current_valid"] is False
        assert z["native_model_tick"] < ew[2]["response_tick"] <= ew[-2]["response_tick"] < ew[-1]["native_close_tick"]
    for z,c in zip(points,live):
        # CSV records reception, JSONL records publication on the same monotonic host clock.
        assert all(str(z[k]) == v for k,v in c.items() if k != "host_elapsed_ns")
        assert 0 <= z["host_elapsed_ns"]-int(c["host_elapsed_ns"]) < 50000000
        idx=z["native_wire_line"]-2
        frame = wire[idx-5:idx+1]
        assert len(frame)==6 and all(int(k["epoch"])==z["epoch"] for k in frame)
        raw = [int(k["ecu_byte"]) for k in frame]
        assert raw[0]==5 and raw[1]==z["sequence"] and raw[-1]==3 and raw[2] in (251,254)
        assert int(frame[-1]["tick"])==z["response_tick"]
        assert z["raw"]==(raw[3] if raw[2]==254 else raw[3]*256+raw[4])
        assert z["native_worker_alive"] is True
    applied = {}
    for l in lines:
        if l.startswith("PLANT_APPLIED,"):
            f = l.split(",")
            assert len(f) == 14 and int(f[1]) not in applied
            applied[int(f[1])] = f
        assert not l.startswith(("VM_FAULT,", "UNKNOWN,"))
    assert len(applied)==len(model)==867
    for i,e in enumerate(model):
        a=applied[i]
        assert int(e["slot"])==i and int(e["native_applied_tick"])==int(a[3])
        assert int(e["retired"])==int(a[6]) and int(e["crank_edges"])==int(a[5])
        assert round(float(e["model_rpm"])*1000)==int(a[4])
    assert all(int(a["retired"])<int(b["retired"]) and int(a["crank_edges"])<=int(b["crank_edges"]) for a,b in zip(model,model[1:]))
    assert all(int(a["response_tick"])<int(b["response_tick"]) for a,b in zip(points,points[1:]))
    on = next(i for i,a in enumerate(model) if a["starter"]=="1")
    off=next(i for i,a in enumerate(model[on+1:],on+1) if a["starter"]=="0")
    opening=int(model[on]["native_applied_tick"])
    rpm=[p for p in points if p["job"]=="STATUS_MOTORDREHZAHL" and p["epoch"]==1]
    z=next(p for p in rpm if p["raw"]==0 and p["response_tick"]<opening)
    b=next(p for p in rpm if p["raw"]>0 and p["response_tick"]>opening)
    after=model[off:]
    assert all(a["starter"]=="0" and a["pedal"]=="0" for a in after)
    begin,end=(int(after[j]["host_elapsed_ns"]) for j in (0,-1))
    seconds=(end-begin)/1e9
    rr=[float(a["model_rpm"]) for a in after]
    assert seconds>=30.0 and 580<min(rr)<=max(rr)<1250
    e1=next(e for e in events if e["event"]=="EPOCH_END")
    e2=next(e for e in events if e.get("epoch")==2 and e["event"]=="IDENTITY")
    gap=[m for m in after if e1["native_close_tick"]<int(m["native_applied_tick"])<e2["native_model_tick"]]
    assert gap and int(gap[-1]["crank_edges"])>int(gap[0]["crank_edges"])
    assert int(model[-1]["retired"])<events[-1]["monotonic_retire_count"]
    assert int(model[-1]["crank_edges"])<events[-1]["crank_edge_count"]
    hsis=[l for l in lines if l.startswith("MODEL_HSI1_EDGE_WINDOW,")]
    assert hsis and max(map(len,hsis))>256 and max(map(len,hsis))<=2048
    return {
        "result":"PASS_LINUX_HEADLESS_STOCK_VIRTUAL_STARTER",
        "run_id":identity, "windows_gui":"NOT_RUN",
        "worker_instances":1, "guest_resets":0,
        "point_wire_joins":len(points), "epochs":2,
        "points_by_epoch":dict(collections.Counter(p["epoch"] for p in points)),
        "before_starter":{"diagnostic_rpm":int(z["diagnostic_display"]),"tick":z["response_tick"]},
        "first_after_starter":{"diagnostic_rpm":int(b["diagnostic_display"]),"tick":b["response_tick"]},
        "starter_on_model_tick":opening,"starter_out_model_tick":int(model[off]["native_applied_tick"]),
        "idle_wall_seconds_after_starter_off":seconds,
        "model_rpm_min_after_starter_off":min(rr),"model_rpm_max_after_starter_off":max(rr),
        "wall_seconds_until_power_off":events[-1]["host_elapsed_ns"]/1e9,
        "model_rows_exact_join":len(model),
        "model_rows_in_epoch_gap":len(gap),
        "long_hsi_records":sum(len(l)>256 for l in hsis),
        "max_hsi_line_length":max(map(len,hsis)),
        "native_power_off_tick":events[-1]["model_tick"],
    }

if __name__ == "__main__":
    if len(sys.argv)!=2:
        sys.exit("usage: python verify_starter_capture.py verification/starter")
    print(json.dumps(verify(Path(sys.argv[1])),ensure_ascii=False,indent=2,sort_keys=True))
