import csv,json,re
from pathlib import Path
p=Path(__file__).resolve().parent
def rows(k,s): return list(csv.DictReader((p/(k+s)).open(),delimiter=";"))
def n(x,key): return int(x[key])
out={}
for k,steps in [("control",117000000),("matched",117000000),("matched_extended",125000000)]:
 log=(p/(k+".log")).read_text()
 assert all(x in log for x in (f"steps={steps}","resets=0","wd=0","HSI_lost=0","HSO_overwrite=0","ROM_check=PASS","cal=b546","cbb3: 0","final411a=0"))
 g=rows(k,".csv.gates.csv"); ch=rows(k,".csv.changes.csv")
 post=[x for x in g if x["phase"]=="2" and x["pc"]=="cb8a"]
 ret=[x for x in g if x["phase"]=="2" and x["pc"]=="cd49"]
 cnt=lambda a:sum(n(x,"count") for x in a)
 assert not any(x["pc"] in ("cbb3","cc6d","cc8d") for x in g)
 assert all((n(x,"bd")&1)==(x["next"]=="cbb0") for x in g if x["pc"]=="cb8a")
 fault=[x for x in ch if n(x,"4006_after")&3 and n(x,"4006_before")!=n(x,"4006_after")]
 assert all(n(x,"4116_after")==0 for x in ch)
 result={"steps":steps,"post_CB8A":cnt(post),"post_BD_bypass":cnt([x for x in post if x["next"]=="cbb0"]),"post_C2_81":cnt([x for x in ret if n(x,"c2")==129]),"fault_changes":fault}
 if k=="control":
    assert result["post_CB8A"]==result["post_BD_bypass"]==1631 and len(fault)==2
 else:
    assert result["post_BD_bypass"]==0 and len(fault)==0
    assert result["post_C2_81"]==(1693 if k=="matched" else 3030)
    assert all(n(x,"c2")&128 for x in ret)
 if k=="matched_extended":
    w=rows(k,".csv.warm.csv")
    phase=[x for x in w if x["phase"]=="2"]
    ce=[x for x in phase if x["pc"]=="ce00"]
    assert cnt(ce)==3044
    assert all(x["next"]=="ce0d" and n(x,"r27")&2 and n(x,"44f1")==0 for x in ce)
    assert not any(x["pc"] in ("ce03","ce08","ce0a") for x in phase)
    result["post_CE00_blocked_R27_1"]=cnt(ce)
    result["post_CE0A"]=0
 out[k]=result
print(json.dumps(out,indent=2))
