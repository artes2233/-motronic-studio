import csv,json,re,hashlib
from pathlib import Path
from bisect import bisect_right
p=Path(__file__).resolve().parent
def rows(d,n):
    with (d/n).open() as f:return list(csv.DictReader(f,delimiter=";"))
def n(x,k):return int(x[k])
def sha(p):return hashlib.file_digest(p.open("rb"),"sha256").hexdigest()
ref=json.loads((p/"reference_inputs.json").read_text())
for v,h in ref["ROMs"].items():assert sha(p/(v+".bin"))==h
for name in ("core58.inc","board.inc","scenario.csv"):assert sha(p/name)==ref[name]
assert sha(p/"mask.bin")==ref["mask"]
windows=[(14000000,18000000),(24000000,27000000),(34000000,37000000),(44000000,48000000)]
out={"runs":{},"pair_prefix":{}}
total=frames_total=strobes_total=0
for v in ("B20","B25","CFAF"):
    a=p/v/"control";b=p/v/"temperature"
    prefix={}
    for name,time in (("trace.csv","cycles"),("bus_outputs.csv","cycle"),("exchange.csv","ack_cycle"),("adc_conversions.csv","cycle"),("mux_publications.csv","cycle"),("cam_phase_native.csv","cycle")):
        x=[z for z in rows(a,name) if n(z,time)<27000000];y=[z for z in rows(b,name) if n(z,time)<27000000]
        assert x==y,(v,name,"prefix");prefix[name]=len(x)
    out["pair_prefix"][v]=prefix
    for case in ("control","temperature"):
        d=p/v/case;log=(d/"summary.txt").read_text()
        assert all(x in log for x in ("status=complete","events=8190/8190","resets=0","watchdog=0","HSI_lost=0","HSO_overwrite=0","overruns=0","collisions=0","ROM_check=PASS","board_frames=208"))
        steps=int(re.search(r"steps=(\d+)",log)[1]);total+=steps
        req=rows(d,"adc_requests.csv")
        for id,ch,raw,t in [(2,0,212,18000000),(3,8,650 if case=="temperature" else 715,27000000),(4,9,280 if case=="temperature" else 206,37000000)]:
            q=[x for x in req if n(x,"id")==id];assert [x["event"] for x in q]==["QUEUED","APPLIED","FIRST_ADC_SAMPLE"]
            assert all(n(x,"channel")==ch and n(x,"requested_raw")==raw and n(x,"target_cycle")==t for x in q)
            assert n(q[2],"observed_raw")==raw and n(q[2],"actual_cycle")>=n(q[1],"actual_cycle")>=t
        t=rows(d,"trace.csv");f=rows(d,"exchange.csv");bus=rows(d,"bus_outputs.csv")
        assert len(f)==208 and f[0]["length"]=="9"
        writes=[z for z in bus if z["address"]=="6040" and z["pc"] in ("e504","e509","e622","e627")]
        assert len(writes)==207*4
        for i,x in enumerate(f[1:]):
            raw=bytes.fromhex(x["data_hex"]);w=n(x,"word_le_raw")
            assert len(raw)==5 and int.from_bytes(raw[3:5],"little")==w==n(x,"ram44d8")
            s=writes[4*i:4*i+4]
            assert [z["pc"] for z in s]==["e504","e509","e622","e627"]
            assert [n(z,"byte") for z in s]==[w&255,w&255,w>>8,w>>8]
            assert n(f[i],"ack_cycle")<n(s[0],"cycle")<=n(s[-1],"cycle")<=n(x,"ack_cycle")
        frames_total+=len(f)-1;strobes_total+=len(writes)
        stats=[]
        for ix,(lo,hi) in enumerate(windows):
            a=[x for x in t if lo<=n(x,"cycles")<hi];b=[x for x in f[1:] if lo<=n(x,"ack_cycle")<hi]
            assert a and b
            vals={k:sorted({n(x,k) for x in a}) for k in ("457C","R8C","D2","D0","D4","44D8","4472","A8","4006","B6")}
            lut=(87,104) if v=="B20" else (112,132)
            assert vals["457C"]==vals["R8C"]==[lut[0 if ix==0 else 1]]
            assert vals["D0"]==[104 if case=="temperature" and ix>=2 else 94]
            assert vals["D4"]==[164 if case=="temperature" and ix>=3 else 182]
            assert vals["A8"]==[65] and vals["4006"]==[0] and vals["B6"]==[2]
            assert vals["4472"]==[2799,2800]
            frame_values=sorted({n(x,"word_le_raw") for x in b})
            assert frame_values==vals["44D8"] and {int(x["command_hex"],16) for x in b}==set(range(6))
            expected=([3234,3235],[3979,3980],[3881,3883],[3898,3899]) if v=="B20" else ([3511,3512],[4139,4140],[4099,4100],[4129,4130])
            assert frame_values==expected[ix if case=="temperature" else min(ix,1)]
            stats.append({"window":[lo,hi],"trace_rows":len(a),"frames":len(b),"raw":vals})
        publish=[]
        if case=="temperature":
            for id,addr,val,pc,derived in [(3,"463c",162,"913b",104),(4,"463d",70,"91aa",164)]:
                sample=next(x for x in req if n(x,"id")==id and x["event"]=="FIRST_ADC_SAMPLE")
                row=next(x for x in rows(d,"mux_publications.csv") if x["address"]==addr and n(x,"stored_raw8")==val and n(x,"cycle")>=n(sample,"actual_cycle"))
                consumer=next(x for x in rows(d,"temperature_consumers.csv") if x["pc"]==pc and n(x,"raw")==derived and n(x,"cycle")>=n(row,"cycle"))
                assert n(row,"cycle")-n(sample,"actual_cycle")==328
                publish.append({"sample":sample,"publication":row,"consumer":consumer})
        out["runs"][v+"/"+case]={"steps":steps,"regular_frames":207,"word_strobes":828,"windows":stats,"temperature_witnesses":publish}
out.update(total_steps=total,regular_frames=frames_total,word_strobes=strobes_total)
print(json.dumps(out,indent=2))
