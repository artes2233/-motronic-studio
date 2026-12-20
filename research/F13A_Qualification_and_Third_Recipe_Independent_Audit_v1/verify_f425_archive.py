#!/usr/bin/env python3
"""Read-only recheck of one archived B25 F425 call and its attributed R20 delta."""
import argparse, csv, hashlib, io, json, zipfile
from bisect import bisect_right
from fractions import Fraction
from pathlib import Path
ROM_PIN="57302f5be00760fae50a1a4e033a19ba7206b0709201f44d5e21f086f4536822"
ZIP_PIN="b3838331456071a80d2e1c496c17cc955d4e6b6b9883d61f3848451e5cd367ea"
MEMBER="v3-step-b25/native_ign.csv"
CSV_PIN="bf3e889a25d05bf407ef9e997f251c415e6203e3550ed3830ff95e83fa044136"
H=lambda b:hashlib.sha256(b).hexdigest()
def need(x,s):
    if not x:raise ValueError(s)
def check_rows(rr):
    num=lambda x,*k:tuple(int(x[n]) for n in k)
    def pick(n,pc,t,transition):
        x=rr[n]
        need((x["pc"],x["exec"],x["next"],int(x["cycle"]))==(pc,pc,transition,t),"PC/tick witness "+str(n))
        return x
    a=pick(3906,"a3da",7122494,"363d");b=pick(3914,"a3dd",7126376,"a3e2");c=pick(3915,"a3e6",7126400,"a3e9")
    d=pick(3916,"a3da",7126602,"363d")
    need(num(rr[3905],"w1a_after")== (0x8252,) and num(a,"w1a","w1a_after")== (0x8254,)*2
         and num(b,"w1a","w1a_after")== (0x8256,)*2 and num(d,"w1a")== (0x825a,),
         "distinct selected 8254 and next 825A descriptors")
    keys=("cd","d2","ad","af","b6")
    need(all(num(rr[n],*keys)==num(rr[n],*(k+"_after" for k in keys))==(66,38,61,61,0)
             for n in range(3906,3916)),"exact input axes and AD/AF snapshot")
    need(num(a,"b49","w20","w20_after")== (30,32872,32872) and num(b,"b49","w20","w20_after")== (67,32872,32872),
         "select-time stale R49 versus returned R49")
    need(num(c,"b49","w20","w20_after")== (67,32902,32835) and
         int(c["w20"])-int(b["w20_after"])==30 and int(c["w20_after"])==(int(c["w20"])-67)&65535,
         "separate +30 immediate and -67 lookup")
    return {n:{k:x[k] for k in ("cycle","pc","exec","next","w20","w20_after","w1a","w1a_after","b49","cd","d2","ad","af","b6")}
            for n in range(3905,3917) for x in (rr[n],)}
def check_rom(data):
    need(len(data)==32768 and H(data)==ROM_PIN,"exact stock B25")
    byte=lambda a:data[a-32768]
    seg=lambda a,n:data[a-32768:a-32768+n]
    word=lambda a:int.from_bytes(seg(a,2),"little")
    slot=0xf8ce+(word(0x8254)&0x1ffe)
    need(slot==0xf942 and word(slot)==0xf425,"descriptor 8254 -> F942 -> F425")
    ops={0xa3da:"ef6092",0xa3dd:"af0149001c",0xa3e2:"651e0020",0xa3e6:"681c20"}
    need(all(seg(pc,len(raw)//2).hex()==raw for pc,raw in ops.items()),"stock call/immediate/lookup opcodes")
    at=0xf425; aa=[]; groups=[]
    for tag,x in ((0xcd,66),(0xd2,38)):
        n=byte(at+1);steps=seg(at+2,n)
        need(byte(at)==tag and n in (12,16) and min(steps)>0,"exact axis identity")
        v=256-sum(steps);knots=[]
        for dv in steps:knots.append(v);v+=dv
        k=bisect_right(knots,x)-1
        w=Fraction(x-knots[k],knots[k+1]-knots[k]);aa.append(knots);groups.append((k,w))
        at+=2+n
    (y,wy),(x,wx)=groups
    reads=[at+len(aa[1])*r+c for r,c in ((y,x),(y,x+1),(y+1,x),(y+1,x+1))]
    v=[byte(k) for k in reads]
    need(at==0xf445 and reads==[0xf482,0xf483,0xf48e,0xf48f] and v==[66,66,72,72]
         and (wy,wx)==(Fraction(3,11),Fraction(4,5)),"independent corner geometry")
    def interp(a,b,w):return a+int((b-a)*w)
    q=interp(interp(256*v[0],256*v[1],wx),interp(256*v[2],256*v[3],wx),wy)
    need((q,q>>8)==(17314,67),"ROM arithmetic cross-check, not a direct observed Q trace")
    return {"descriptor":"8254","slot":"F942","map":"F425","exact_rom_opcodes":{f"{p:04X}":s for p,s in ops.items()},
       "cd_bracket":aa[0][y:y+2],"d2_bracket":aa[1][x:x+2],"d2_identifiable_from_lookup_high":False,
       "corners":{f"{a:04X}":b for a,b in zip(reads,v)},"q8_predicted":q,"raw_high_observed":67}
def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument("archive",type=Path);p.add_argument("rom",type=Path);a=p.parse_args()
    zbytes=a.archive.read_bytes()
    need(H(zbytes)==ZIP_PIN,"exact original archive")
    with zipfile.ZipFile(io.BytesIO(zbytes)) as z:
        need(z.namelist().count(MEMBER)==1,"single exact source CSV member")
        b=z.read(MEMBER)
    need(H(b)==CSV_PIN,"exact member, not a row pasted from another profile")
    rr={}
    with io.TextIOWrapper(io.BytesIO(b),encoding="ascii",newline="") as f:
        for n,x in enumerate(csv.DictReader(f,delimiter=";"),2):
            if n in range(3905,3917):rr[n]=x
            if n>=3916:break
    row_proof=check_rows(rr);detail=check_rom(a.rom.read_bytes())
    rejects={}
    for name,line,key,bad,reason in (("same lookup value with unobserved D2",3906,"d2","39","exact input axes"),
        ("fold +30 into returned lookup",3914,"b49","30","stale R49"),
        ("next descriptor treated as F425",3916,"w1a","33364","distinct selected")):
        mutant={n:dict(x) for n,x in rr.items()};mutant[line][key]=bad
        try:check_rows(mutant)
        except ValueError as ex:
            need(reason in str(ex),"wrong negative check");rejects[name]=str(ex)
        else:raise ValueError("accepted "+name)
    print(json.dumps({"archive_sha256":ZIP_PIN,"member":MEMBER,"member_sha256":CSV_PIN,"rom_sha256":ROM_PIN,
      "archive_reopened":True,"rows":row_proof,"stock_model_formula":detail,"raw_r20":{
      "before":32872,"plus_immediate":30,"mid":32902,"minus_lookup":67,"after":32835,"net":-37},"negative_tests":rejects,
      "provenance":"archived instruction snapshots + static exact B25 ROM; not a new VM, direct per-cell capture, treatment, physical units or invariant ignition output"},indent=2,sort_keys=True))
if __name__=="__main__":main()
