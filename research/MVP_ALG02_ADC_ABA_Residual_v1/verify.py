"""Independent source-row verification, no VM or hardware actions."""
import csv,hashlib,io,json,sys,zipfile
from pathlib import Path
src,out=map(Path,sys.argv[1:])
sha=lambda b:hashlib.sha256(b).hexdigest()
assert sha(src.read_bytes())=="500f7b7acfc50fabc7f4dc3598d88916b7b283607549f53f3689fd10f55dff30"
report=json.loads((out/"report.json").read_text())
maps=json.loads((out/"map_observations.json").read_text())
changes=json.loads((out/"frame_changes.json").read_text())
with zipfile.ZipFile(src) as z:
    cache={}
    def get(n):
        if n not in cache:
            b=z.read(n);cache[n]=(sha(b),list(csv.DictReader(io.StringIO(b.decode()),delimiter=";")))
        return cache[n]
    def check(e):
        h,a=get(e["member"])
        assert e["member_sha256"]==h and a[e["line"]-2]==e["raw"]
        assert e["archive_sha256"]==report["source_sha256"]
    for e in maps+changes:check(e)
    assert len({(e["member"],e["line"]) for e in maps})==1461
    for case in ("base","aba"):
        a=report["runs"][case]
        for e in [a["final"],a["final_frame"],a["observed_equal_load_suffix_first"],*a["last_map_observations"].values()]:check(e)
        _,f=get(case+"/exchange.csv")
        actual=[(int(x["ack_cycle"]),int(x["word_le_raw"])-int(y["word_le_raw"])) for y,x in zip(f[1:],f[2:]) if int(x["ack_cycle"])>=26000000 and x["word_le_raw"]!=y["word_le_raw"]]
        assert actual==[(x["tick"],x["delta_raw"]) for x in a["post26M_frame_changes"]]
        _,t=get(case+"/trace.csv")
        assert all(all(x[k]==a["final"]["raw"][k] for k in ("457C","R8C","44D0","44CE","D2","4472")) for x in t[a["observed_equal_load_suffix_first"]["line"]-2:])
    assert report["cause_status"]=="UNKNOWN_INTERNAL_STATE_NOT_LOGGED"
    assert report["runs"]["aba"]["post26M_intervals"]==[1920030,1919920,1920038,1919994]
print("PASS: 1461 map source rows, frame transition and suffix joins, final witnesses, no causal overclaim")
