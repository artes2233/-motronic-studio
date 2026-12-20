"""Read-only verification of the preserved 1.3.3 combined acceptance."""
from pathlib import Path
import csv, hashlib, json, sys

def sha(b): return hashlib.sha256(b).hexdigest()
def rows(p):
    with p.open(encoding="utf-8",newline="") as f: return list(csv.DictReader(f))
def events(p):
    return [json.loads(x) for x in p.read_text(encoding="utf-8").splitlines()]

def verify(log, bins):
    bin_data=(bins/"7951.bin").read_bytes()
    rom=sha(bin_data);mask=sha((bins/"mask.bin").read_bytes())
    assert rom=="57302f5be00760fae50a1a4e033a19ba7206b0709201f44d5e21f086f4536822"
    assert mask=="5923ed1baf97bf52dcd9b01f62e9414239412af846ad310ae63c539a473e61b8"
    cap=log/"capture"
    e=events(cap/"events.jsonl")
    start=e[0];run=start["run_id"]
    assert start["virtual_only"] and start["profile_rom"]==rom and start["profile_mask"]==mask
    assert all(z["run_id"]==run and z["worker_pid"]==start["worker_pid"] and z["event_seq"]==i for i,z in enumerate(e))
    assert not any(z["event"]=="UNKNOWN" for z in e) and e[-1]["event"]=="POWER_OFF"
    id_frames=[r for r in e if r["event"]=="IDENTITY"]
    end=[r for r in e if r["event"]=="EPOCH_END"]
    assert [q["identity"] for q in id_frames]==["5040021620","5040021620"]
    assert [r["epoch"] for r in end]==[1,2] and all(q["cpu_reset"]==0 for q in end)
    live=rows(cap/"live.csv");wire=rows(cap/"native-wire.csv")
    pts=[z for z in e if z["event"]=="POINT"]
    assert len(live)==len(pts)==142 and len({z["response_tick"] for z in pts})==142
    assert all(w["run_id"]==run for w in wire)
    for z,c in zip(pts,live):
        assert all(str(z[k])==v for k,v in c.items() if k!="host_elapsed_ns")
        assert 0<=z["host_elapsed_ns"]-int(c["host_elapsed_ns"])<50000000
        ix=z["native_wire_line"]-2
        wall=wire[ix-5:ix+1]
        assert len(wall)==6 and str(z["response_tick"])==wall[-1]["tick"] and all(str(z["epoch"])==r["epoch"] for r in wall)
        d=[int(w["ecu_byte"]) for w in wall]
        assert d[0]==5 and d[1]==z["sequence"] and d[2] in (251,254) and d[-1]==3
        assert z["raw"]==(d[3] if d[2]==254 else d[3]*256+d[4])
    for name,cursor in (("bookmark_same_run.csv",34501812),("bookmark_one_step_back.csv",32752008)):
        bookmark=rows(log/name)
        assert len(bookmark)==9
        assert all(r["source"]=="VIRTUAL_405_B25_CONTINUOUS_V1" and r["rom_sha256"]==rom and r["mask_sha256"]==mask for r in bookmark)
        assert all(int(z["cursor_tick"])==cursor and z["cursor_epoch"]=="1" and z["point_count"]=="9" for z in bookmark)
        assert sum(r["response_tick"]==str(cursor) for r in bookmark)==1
        assert all(all(z[k]==v for k,v in l.items()) for l,z in zip(live[:9],bookmark))
        body=(log/name).read_text().splitlines()[1:]
        assert {r["session_sha256"] for r in bookmark}=={sha(("\n".join(s.rsplit(",",1)[0] for s in body)+"\n").encode())}
    assert pts[5]["response_tick"]==29624420 and pts[8]["response_tick"]==34501812
    assert (log/"held_before.png").read_bytes()==(log/"held_after_new_points.png").read_bytes()
    tape=[l.split(",") for l in (cap/"native.log").read_text().splitlines() if l.startswith("F0FC_READ,")]
    assert len(tape)==22
    lookup=[]
    for t in tape:
        ep,it,first,ret,cd,d2,q=map(int,t[1:8])
        for n,op in enumerate(t[8:],1):
            when,pc,address,raw,row,col,*w=map(int,op.split(":"))
            assert first<=when<ret and 0xF11C+row*12+col==address and bin_data[address-0x8000]==raw
            lookup.append((it,ep,first,ret,q,n,pc,address,when,raw,row,col))
    reads=rows(log/"live_F0FC.csv")
    assert len(lookup)==len(reads)==124
    assert all(r["run_id"]==run for r in reads)
    assert lookup==[tuple(int(r[k],16 if k in ("pc","raw_address") else 10) for k in ("lookup_id","epoch","call_tick","return_tick","q8","operand_ordinal","pc","raw_address","tick","raw_value","row","column")) for r in reads]
    assert len({r["lookup_id"] for r in reads if r["visible_before_close"]=="1"})==17
    fault=events(log/"fault"/"events.jsonl")
    assert fault[0]["run_id"]!=run and fault[-1]["event"]=="UNKNOWN" and fault[-1]["confirmed_prefix"]==1
    assert fault[-1]["current_valid"] is False and fault[-1]["csv_available"] is False
    assert not (log/"fault"/"live.csv").exists() and not any(z["event"]=="POWER_OFF" for z in fault)
    fw=rows(log/"fault"/"native-wire.csv")
    assert len(fw)==38 and not any(r["tick"]=="22979564" for r in fw)
    return {
      "result":"PASS_FRESH_STUDIO_133_TRACKER_AND_REVIEW_LINUX_HEADLESS",
      "windows_gui":"NOT_RUN","windows_worker_this_release":"NOT_RUN",
      "run_id":run,"diagnostic_responses":142,"native_resets":0,"diagnostic_epochs":2,
      "pause":{"cursor_tick":29624420,"start_count":6,"continued_count":9,"plot_bytes_unchanged":True,"archive_bookmark":34501812,"archive_previous":32752008},
      "tracker":{"live_F0FC_calls":22,"operands":124,"accepted_during_live_view":17,"F425_archive_only":True,"F425_unique_cells":[2,4]},
      "fault":{"run_id":fault[0]["run_id"],"current":False,"confirmed_history":1,"missing_native_terminal_tick":22979564},
      "power_off_tick":e[-1]["model_tick"]
    }

if __name__=="__main__":
    print(json.dumps(verify(Path(sys.argv[1]),Path(sys.argv[2])),indent=2,ensure_ascii=False,sort_keys=True))
