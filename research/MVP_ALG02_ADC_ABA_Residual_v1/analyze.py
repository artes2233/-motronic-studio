"""MVP-ALG-02: read-only projection of the coordinator's exact archive."""
import csv,hashlib,io,json,sys,zipfile
from pathlib import Path
from collections import Counter
PIN="500f7b7acfc50fabc7f4dc3598d88916b7b283607549f53f3689fd10f55dff30"
ROM="57302f5be00760fae50a1a4e033a19ba7206b0709201f44d5e21f086f4536822"
def sha(b):return hashlib.sha256(b).hexdigest()
def main(src,out):
    assert sha(src.read_bytes())==PIN
    out.mkdir(exist_ok=False)
    with zipfile.ZipFile(src) as z:
        assert z.testzip() is None
        manifest=z.read("SHA256SUMS").decode().splitlines()
        for l in manifest:
            h,n=l.split(maxsplit=1);assert sha(z.read(n.strip().lstrip("*").removeprefix("./")))==h
        assert len(manifest)==30
        audit=json.loads(z.read("audit.json"));assert audit["rom_sha256"]==ROM
        def rows(n):return list(csv.DictReader(io.StringIO(z.read(n).decode()),delimiter=";"))
        def wit(case,member,line,row,tick):
            name=case+"/"+member
            return dict(run_id="MVP-ROOT-ADC-ABA-01/"+case,rom_sha256=ROM,archive_sha256=PIN,member=name,member_sha256=sha(z.read(name)),line=line,tick=tick,raw=row)
        t={c:rows(c+"/trace.csv") for c in ("base","aba")}
        assert all(len(x)==2250 for x in t.values())
        assert t["base"][:750]==t["aba"][:750]
        keys=[k for k in t["base"][0] if k not in ("step","cycles","pc_hex","timer2")]
        final_equal=[k for k in keys if t["base"][-1][k]==t["aba"][-1][k]]
        assert set(keys)-set(final_equal)=={"44D8"}
        result={"scope":"VERIFIED_ARCHIVE_ONLY","source_sha256":PIN,"rom_sha256":ROM,"new_vm_steps":0,"final_equal_raw_fields":final_equal,"runs":{}}
        maps=[]; changes=[]
        for c in t:
            a=t[c]; m=rows(c+"/maps.csv"); f=rows(c+"/exchange.csv")
            assert len(f)==446 and len(m)==(720 if c=="base" else 741)
            assert f[0]["length"]=="9"
            for i,x in enumerate(f[1:],3):
                raw=bytes.fromhex(x["data_hex"])
                assert len(raw)==5 and int.from_bytes(raw[3:5],"little")==int(x["word_le_raw"])==int(x["ram44d8"])
            for i,x in enumerate(m,2):
                maps.append(wit(c,"maps.csv",i,x,int(x["cycle"])))
            tail=[(i,x) for i,x in enumerate(m,2) if 30000000<=int(x["cycle"])]
            counts=Counter(x["kind"] for _,x in tail)
            for _,x in tail:
                assert x["axis_cd"]=="50" and x["axis_d2"]=="88" and x["axis_c9"]=="25"
                if x["kind"]=="base_map_q8_8":assert x["table_ptr"]=="f0fc" and x["descriptor_raw"]=="8228" and x["result_q8_8"]=="33322"
                else:assert x["table_ptr"]=="f8c4" and x["result_q8_8"]=="13568"
            fc=[]
            for i,(prev,x) in enumerate(zip(f[1:],f[2:]),4):
                if int(x["ack_cycle"])>=24000000 and prev["word_le_raw"]!=x["word_le_raw"]:
                    e=wit(c,"exchange.csv",i,x,int(x["ack_cycle"]))
                    e["previous_word_raw"]=int(prev["word_le_raw"]);e["delta_raw"]=int(x["word_le_raw"])-e["previous_word_raw"]
                    fc.append(e);changes.append(e)
            stair=[e for e in fc if e["tick"]>=26000000]
            assert all(e["delta_raw"] in (-165,-166) for e in stair)
            gaps=[y["tick"]-x["tick"] for x,y in zip(stair,stair[1:])]
            # Same ADC/LUT and load after return; record first suffix with equality of specified fields.
            eq_fields=["457C","R8C","44D0","44CE","D2","4472"]
            target={k:t["base"][-1][k] for k in eq_fields}
            lastbad=max((i for i,x in enumerate(a) if any(x[k]!=target[k] for k in eq_fields)),default=-1)
            suffix=a[lastbad+1:]
            result["runs"][c]={"final":wit(c,"trace.csv",2251,a[-1],int(a[-1]["cycles"])),
                "last_map_observations":{k:wit(c,"maps.csv",i,x,int(x["cycle"])) for k in counts for i,x in [next((i,x) for i,x in reversed(tail) if x["kind"]==k)]},
                "tail_map_counts":dict(counts),"tail_map_window_start":30000000,
                "regular_frames":445,"final_frame":wit(c,"exchange.csv",447,f[-1],int(f[-1]["ack_cycle"])),
                "observed_equal_load_suffix_first":wit(c,"trace.csv",lastbad+3,suffix[0],int(suffix[0]["cycles"])),
                "post26M_frame_changes":stair,"post26M_intervals":gaps}
        base,aba=result["runs"]["base"],result["runs"]["aba"]
        assert int(aba["final"]["raw"]["44D8"])-int(base["final"]["raw"]["44D8"])==330
        assert len(base["post26M_frame_changes"])==1 and len(aba["post26M_frame_changes"])==5
        result["final_difference_raw"]=330
        result["final_difference_percent_of_base"]=330/5289*100
        result["cause_status"]="UNKNOWN_INTERNAL_STATE_NOT_LOGGED"
        result["candidate_witnesses_needed"]=["R42 at E40B","44E2 and 464E at E40B/E418","411A at E49C","455A at E4BC","44D8 at E4D5","44EA at C69D","44D4 at C6C9","producer and write tick for any differing intermediate"]
        for n,obj in [("report.json",result),("map_observations.json",maps),("frame_changes.json",changes)]:
            (out/n).write_text(json.dumps(obj,ensure_ascii=False,separators=(",",":")),encoding="utf8")
        print(json.dumps({"verified_manifest_members":len(manifest),"map_rows":len(maps),"trace_rows":sum(map(len,t.values())),"regular_frames":890,"final_equal_fields":len(final_equal),"final_difference":330,"tail":{k:{"map_counts":v["tail_map_counts"],"load_suffix_first":v["observed_equal_load_suffix_first"]["tick"],"steps":[(x["tick"],x["delta_raw"]) for x in v["post26M_frame_changes"]],"gaps":v["post26M_intervals"]} for k,v in result["runs"].items()}},indent=2))
if __name__=="__main__":main(Path(sys.argv[1]),Path(sys.argv[2]))
