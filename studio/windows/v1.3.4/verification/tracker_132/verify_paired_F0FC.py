"""Offline comparison of finished stock virtual runs; no execution or I/O to a device."""
from pathlib import Path
import collections
import csv
import hashlib
import json
import sys

def verify(archive_dir, bin_path):
    rawbin=Path(bin_path).read_bytes()
    b25="57302f5be00760fae50a1a4e033a19ba7206b0709201f44d5e21f086f4536822"
    mask="5923ed1baf97bf52dcd9b01f62e9414239412af846ad310ae63c539a473e61b8"
    assert hashlib.sha256(rawbin).hexdigest()==b25
    stages={}
    overview={}
    for label in ("A_without_overlay","B_with_overlay"):
        cap=archive_dir/label
        ev=[json.loads(s) for s in (cap/"events.jsonl").read_text().splitlines()]
        start=ev[0]
        identity=start["run_id"]
        assert start["profile_rom"]==b25 and start["profile_mask"]==mask and start["virtual_only"] is True
        assert all(x["run_id"]==identity and x["worker_pid"]==start["worker_pid"] for x in ev)
        assert len([x for x in ev if x["event"]=="POINT"])==42
        assert not any(x["event"]=="UNKNOWN" for x in ev)
        assert ev[-1]["event"]=="POWER_OFF" and ev[-2]["event"]=="EPOCH_END" and ev[-2]["cpu_reset"]==0
        d={}
        for name in ["live.csv","model.csv","native-wire.csv","verified-F0FC-reads.csv"]:
            with (cap/name).open() as fd:
                rows=list(csv.DictReader(fd))
                assert rows and all(r["run_id"]==identity for r in rows)
                d[name]=rows
        events=(cap/"native.log").read_bytes()
        source_frames=[[int(x) for x in raw.decode().split(",")[1:8]] for raw in events.splitlines() if raw.startswith(b"F0FC_READ,")]
        source_reads=[]
        for raw, header in zip([s.decode().split(",")[8:] for s in events.splitlines() if s.startswith(b"F0FC_READ,")],source_frames):
            ep, lookup, call, returned, cd, d2, q=header
            for n,row in enumerate(raw,1):
                tick,pc,addr,v,y,x,num,den,z=map(int,row.split(":"))
                assert call<=tick<returned and addr==0xF11C+12*y+x
                assert rawbin[addr-0x8000]==v
                source_reads.append([ep,lookup,call,returned,q,n,pc,addr,tick,v,y,x])
        csv_reads=d["verified-F0FC-reads.csv"]
        verified=[[int(r[p],16 if p in ("pc","raw_address") else 10) for p in ("epoch","lookup_id","call_tick","return_tick","q8","operand_ordinal","pc","raw_address","tick","raw_value","row","column")] for r in csv_reads]
        assert verified==source_reads and len(verified)==128 and len(source_frames)==22
        if label.startswith("B_"): assert all(r["visible_before_close"]=="1" for r in csv_reads)
        else: assert all(r["visible_before_close"]=="0" for r in csv_reads)
        stages[label]=(events,d)
        overview[label]={"run_id":identity,"completed_jobs":42,"native_lookups":22,"operand_reads":128,"distinct_cells":len({z[7] for z in verified}),"eligible_lookup_ids_before_close":len({r["lookup_id"] for r in csv_reads if r["visible_before_close"]=="1"}),"native_close_tick":ev[-2]["native_close_tick"],"power_off_tick":ev[-1]["model_tick"]}
    a,b=overview
    assert overview[a]["run_id"]!=overview[b]["run_id"]
    da,db=stages[a],stages[b]
    assert da[0]==db[0], "Observer/UI changed native stderr"
    ignore={"run_id","host_elapsed_ns","visible_before_close"}
    normalize=lambda d:[tuple((k,v) for k,v in r.items() if k not in ignore) for r in d]
    for n in da[1]: assert normalize(da[1][n])==normalize(db[1][n]),n
    return dict(status="PASS_NATIVE_F0FC_STOCK_PAIR",fresh_virtual_runs=overview,decoded_stock_bytes=2*128,unchanged_native_roles=["native.log","native-wire.csv","live.csv","model.csv","verified-F0FC-reads.csv"],physical=False,windows_gui="NOT_RUN",cloud_x_server="NOT_RUN_CANNOT_OPEN_LOCAL_X_SOCKET",f425="ARCHIVE_ONLY",f838="QA_ONLY",maps_structural=99)

if __name__=="__main__":
    print(json.dumps(verify(Path(sys.argv[1]),Path(sys.argv[2])),indent=2,ensure_ascii=False,sort_keys=True))
