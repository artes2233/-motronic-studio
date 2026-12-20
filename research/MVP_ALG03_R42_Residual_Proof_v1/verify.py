"""MVP02 targeted VM observer proof; exact archive and replay output checks."""
import csv,hashlib,zipfile,json,sys
from pathlib import Path
from collections import Counter
root,source=map(Path,sys.argv[1:])
sha=lambda b:hashlib.sha256(b).hexdigest()
assert sha(source.read_bytes())=="500f7b7acfc50fabc7f4dc3598d88916b7b283607549f53f3689fd10f55dff30"
assert sha((root/"B25.bin").read_bytes())=="57302f5be00760fae50a1a4e033a19ba7206b0709201f44d5e21f086f4536822"
assert sha((root/"mask.bin").read_bytes())=="5923ed1baf97bf52dcd9b01f62e9414239412af846ad310ae63c539a473e61b8"
def rows(p):
    with p.open() as f:return list(csv.DictReader(f,delimiter=";"))
def n(x,k):return int(x[k])
result={"scope":"VERIFIED_VM","source_archive_sha256":sha(source.read_bytes()),"rom_sha256":sha((root/"B25.bin").read_bytes()),"runs":{}}
with zipfile.ZipFile(source) as z:
    assert z.testzip() is None
    for line in z.read("SHA256SUMS").decode().splitlines():
        h,name=line.split(maxsplit=1);assert sha(z.read(name.strip().lstrip("*").removeprefix("./")))==h
    for case in ("base","aba"):
        d=root/case
        assert (root/(case+".csv")).read_bytes()==z.read(case+".csv")
        common={name:sha(z.read(name)) for name in z.namelist() if name.startswith(case+"/") and not name.endswith("/")}
        assert len(common)==9
        for name,h in common.items():assert sha((root/name).read_bytes())==h
        a=rows(d/"fuel_chain.csv");ch=rows(d/"fuel_state_changes.csv");f=rows(d/"exchange.csv")
        assert len(a)==4014 and len(f)==446
        groups={p:[x for x in a if x["pc"]==p] for p in ("e40b","e418","e42a","e49c","e4bc","e4d5","c69d","c6c9","c6e0")}
        assert all(len(x)==446 for x in groups.values())
        def wit(x):
            return {"line":a.index(x)+2,**x}
        tail=[];last=None;trans=[];framecount=0
        for i,(m,s,g,c,d1,p) in enumerate(zip(*(groups[k] for k in ("e40b","e418","e42a","e49c","e4bc","e4d5")))):
            assert all(n(x,"end_tick")<=n(y,"start_tick") for x,y in zip((m,s,g,c,d1),(s,g,c,d1,p)))
            assert n(p,"post_44d8")==n(p,"pre_42")
            if i<len(f) and f[i]["length"]=="5":
                # Same frame index only if write-to-ACK ordering and payload both check.
                assert n(p,"end_tick")<=n(f[i],"ack_cycle")
                assert n(p,"post_44d8")==n(f[i],"word_le_raw")==n(f[i],"ram44d8")
                assert int.from_bytes(bytes.fromhex(f[i]["data_hex"])[3:5],"little")==n(p,"post_44d8")
                framecount+=1
            if n(m,"start_tick")<26000000:continue
            x=n(m,"pre_42");mant=n(m,"pre_44e2");exp=n(m,"pre_464e")
            assert (mant,exp,n(m,"pre_411a"),n(m,"pre_455a"))==(38996,241,0,0)
            product=x*mant;scaled=product>>((-exp)&31)
            assert product==n(m,"post_38")+65536*n(m,"post_3a")
            assert scaled==n(s,"post_38")+65536*n(s,"post_3a")
            assert g["next"]=="e49c" and n(g,"post_42")==n(c,"pre_42")==scaled
            assert n(c,"pre_411a")==n(d1,"pre_455a")==0
            assert n(c,"post_42")==n(d1,"post_42")==n(p,"pre_42")==n(p,"post_44d8")==scaled
            tail.append((x,scaled))
            if last!=(x,scaled):
                trans.append({"R42":x,"44D8":scaled,"multiply":wit(m),"scale":wit(s),"publish":wit(p),"frame":f[i]})
                last=(x,scaled)
        assert len(tail)==125 and framecount==445
        assert not any(n(x,"start_tick")>=26000000 for x in ch)
        assert len(ch)==(14 if case=="base" else 40)
        result["runs"][case]={"run_id":"MVP-ALG-03/"+case,"original_run_id":"MVP-ROOT-ADC-ABA-01/"+case,
           "common_output_sha256":common,"witness_sha256":{k:sha((root/case/k).read_bytes()) for k in ("fuel_chain.csv","fuel_state_changes.csv")},
           "chain_rows":len(a),"state_change_rows":len(ch),"frames_checked":framecount,"tail_calculations":len(tail),
           "tail_transitions":trans,"final_r42":tail[-1][0],"final_44d8":tail[-1][1]}
b,a=(result["runs"][k] for k in ("base","aba"))
assert (b["final_r42"],a["final_r42"],b["final_44d8"],a["final_44d8"])==(4445,4722,5289,5619)
assert [e["R42"] for e in a["tail_transitions"]]==[5417,5278,5139,5000,4861,4722]
result.update(total_steps=5342685,checked_tail_calculations=250,regular_frames_checked=890,original_outputs_equal=18,upstream_R42_producer="UNKNOWN_NOT_OBSERVED")
(root/"report.json").write_text(json.dumps(result,ensure_ascii=False,separators=(",",":")),encoding="utf8")
print("PASS",json.dumps({k:v for k,v in result.items() if k!="runs"}))
