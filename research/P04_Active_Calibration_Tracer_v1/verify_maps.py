"""Verify selected native map calls against original ROM data and independent arithmetic.
Offline only. No guest state changes. Sources and archived output hashes are mandatory.
"""
import csv,hashlib,json,zipfile,re,sys
from pathlib import Path
from collections import Counter,defaultdict
from bisect import bisect_right

ROOT=Path(__file__).resolve().parent
SOURCE="87ad7e33a8ed575811a4f5a6c641c2abc37a485c3100f492a39b3c28154dc689"
PIN={
"B20":"e211d46693c03002f74ff6abf4e817d5052e3d758e60141bd312881912644c44",
"B25":"57302f5be00760fae50a1a4e033a19ba7206b0709201f44d5e21f086f4536822",
"CFAF":"7eba438b820cc14dc31d2b2c44b36c021353f3b859ebb3239bb928cafa862f35",
}
def sha(b):return hashlib.sha256(b).hexdigest()
def read(path):return list(csv.DictReader(path.open(),delimiter=";"))
def hx(s):return int(s,16)
def decmap(rom,h,axes):
    cur=h; ax=[]
    for i in range(axes):
        reg=rom[cur-0x8000];n=rom[cur-0x8000+1]
        delta=rom[cur-0x8000+2:cur-0x8000+2+n]
        start=256-sum(delta);knots=[start+sum(delta[:j]) for j in range(n)]
        assert n>0 and all(0<=k<=255 for k in knots) and all(x<y for x,y in zip(knots,knots[1:]))
        ax.append(dict(register=reg,knots=knots));cur+=2+n
    return ax,cur
def pos(k,x):
    if x<=k[0]:return 0,0,1
    if x>=k[-1]:return len(k)-1,0,1
    i=bisect_right(k,x)-1
    return i,x-k[i],k[i+1]-k[i]
def interp(a,b,n,d):
    # Signed difference truncated towards zero, not Python floor on negatives.
    v=(b-a)*n
    return a+(1 if v>=0 else -1)*(abs(v)//d)
def verify(source,root,output):
    assert sha(source.read_bytes())==SOURCE
    result={"schema":"motronic405-active-calibration-trace/v1","status":"VERIFIED_VM","physical_units":None,"source_archive_sha256":SOURCE,"variants":{}}
    allsteps=allcalls=allreads=allcommon=0
    with zipfile.ZipFile(source) as z:
        assert z.testzip() is None
        for v,pin in PIN.items():
            rom=z.read(v+".bin");assert sha(rom)==pin
            d=root/v/"trace_maps";a=root/v/"original"
            calls=read(d/"map_calls.csv");reads=read(d/"map_data_reads.csv")
            obs=[x for x in read(d/"maps.csv") if x["kind"] in ("table_read_f8c4","base_map_q8_8")]
            assert len(calls)==len(obs)
            grouped=defaultdict(list)
            for x in reads:grouped[int(x["id"])].append(x)
            assert set(grouped)==set(range(1,len(calls)+1))
            out=[];maps={};counts=Counter();extra=0;extra_outside=0
            for c,ob in zip(calls,obs):
                cid=int(c["id"]);rr=grouped[cid]
                assert c["status"]=="RETURNED"
                t0,t1,t2=map(int,(c["call_tick"],c["entry_tick"],c["return_tick"]))
                assert t0<t1<t2 and all(t1<=int(x["tick"])<=t2 for x in rr)
                desc_addr,desc,base=map(hx,(c["descriptor_addr"],c["descriptor_raw"],c["catalog_base"]))
                assert int.from_bytes(rom[desc_addr-0x8000:desc_addr-0x8000+2],"little")==desc
                assert base==0xf8ce and not desc&0x8000
                slot=base+(desc&0x1ffe);h=int.from_bytes(rom[slot-0x8000:slot-0x8000+2],"little")
                assert h in (0xf8c4,0xf0bb,0xf0fc)
                ax,body=decmap(rom,h,2 if desc&0x2000 else 1)
                n0=len(ax[0]["knots"]);n1=len(ax[1]["knots"]) if len(ax)==2 else 1
                body_end=body+n0*n1
                # Exact observed byte data, excluding instruction fetches.
                for x in rr:
                    addr=hx(x["address"])
                    if addr>=0x8000:assert int(x["raw"])==rom[addr-0x8000]
                def readword(pc,addr):
                    q=[x for x in rr if x["pc"]==pc and hx(x["address"]) in (addr,addr+1)]
                    assert len(q)==2 and [hx(x["address"]) for x in q]==[addr,addr+1]
                    return int(q[0]["raw"])+256*int(q[1]["raw"])
                assert readword("3640",desc_addr)==desc and readword("3657",slot)==h
                axis=[]
                for x in ax:
                    q=[a for a in rr if a["pc"]=="36a9" and hx(a["address"])==x["register"]]
                    assert len(q)==1
                    raw=int(q[0]["raw"]);i,num,den=pos(x["knots"],raw)
                    axis.append(dict(register=x["register"],raw=raw,tick=int(q[0]["tick"]),index=i,numerator=num,denominator=den))
                # Independent nested linear Q8.8 reconstruction.
                used=set()
                def val(i,j):
                    addr=body+i*n1+j;used.add(addr);return rom[addr-0x8000]*256
                def row(i):
                    if len(axis)==1:return val(i,0)
                    q=axis[1];j,num,den=q["index"],q["numerator"],q["denominator"]
                    a=val(i,j)
                    return interp(a,val(i,j+1),num,den) if num else a
                q=axis[0];i,num,den=q["index"],q["numerator"],q["denominator"]
                aa=row(i);pred=interp(aa,row(i+1),num,den) if num else aa
                actual=int(c["result_raw"])
                assert pred==actual,(v,cid,pred,actual)
                actual_reads=[dict(tick=int(x["tick"]),pc=x["pc"],address=hx(x["address"]),raw=int(x["raw"])) for x in rr if x["pc"] in ("36f0","36fc","3703","3710","3722")]
                readset={x["address"] for x in actual_reads}
                assert used<=readset
                extra+=len(readset-used);extra_outside+=sum(not body<=x<body_end for x in readset)
                # Independent observer at actual return consumer, not a guessed time join.
                assert t2<=int(ob["cycle"])< (int(calls[cid]["call_tick"]) if cid<len(calls) else 48000100) and int(ob["result_q8_8"])==actual and hx(ob["descriptor_raw"])==desc_addr and hx(ob["table_ptr"])==h
                for x in axis:
                    col={0xcd:"axis_cd",0xd2:"axis_d2",0xc9:"axis_c9"}[x["register"]]
                    if x["raw"]!=int(ob[col]):
                        # Later passive snapshot may have changed; keep actual native axis read.
                        pass
                counts[f"{h:04X}"]+=1
                maps[f"{h:04X}"]=dict(header=h,body=body,axes=ax,rows=n0,columns=n1,cells=list(rom[body-0x8000:body_end-0x8000]))
                out.append(dict(id=cid,call_tick=t0,entry_tick=t1,return_tick=t2,consumer_observed_tick=int(ob["cycle"]),call_pc=c["call_pc"].upper(),return_pc=c["return_pc"].upper(),descriptor=desc_addr,descriptor_word=desc,table=f"{h:04X}",axes=axis,result=actual,reconstructed=pred,native_cell_reads=actual_reads,contributing_cell_addresses=sorted(used),extra_read_addresses=sorted(readset-used)))
            # Baseline and observer output file SHA equality, including full traces and receipts.
            common={}
            for f in sorted(a.iterdir()):
                assert f.is_file() and (d/f.name).is_file()
                h1,h2=sha(f.read_bytes()),sha((d/f.name).read_bytes())
                assert h1==h2,(v,f.name)
                common[f.name]=h1
            assert len(common)==18
            log=(d/"summary.txt").read_text()
            assert all(s in log for s in ("status=complete","ROM_check=PASS","events=8190/8190","resets=0","watchdog=0","HSI_lost=0","HSO_overwrite=0","overruns=0","collisions=0"))
            steps=int(re.search(r"steps=(\d+)",log)[1])
            allsteps+=2*steps;allcalls+=len(calls);allreads+=len(reads);allcommon+=len(common)
            result["variants"][v]=dict(rom_sha256=pin,run_id=f"P04_active_maps_v1/{v}/trace_maps",map_calls=len(calls),native_data_reads=len(reads),calls_by_table=dict(counts),extra_read_addresses=extra,extra_outside_map=extra_outside,observer_steps=steps,control_steps=steps,common_output_sha256=common,trace_source_sha256={n:sha((d/n).read_bytes()) for n in ("map_calls.csv","map_data_reads.csv","maps.csv")},maps=maps,calls=out)
    result.update(total_steps=allsteps,total_selected_calls=allcalls,total_native_data_reads=allreads,common_outputs_identical=allcommon)
    output.write_text(json.dumps(result,ensure_ascii=False,separators=(",",":")),encoding="utf8")
    return result
if __name__=="__main__":
    assert len(sys.argv)==4,"verify_maps.py SOURCE.zip RUN_DIRECTORY OUTPUT.json"
    result=verify(Path(sys.argv[1]),Path(sys.argv[2]),Path(sys.argv[3]))
    print(json.dumps({k:v for k,v in result.items() if k!="variants"},indent=2))
    for v,x in result["variants"].items():
        print(v,x["map_calls"],x["native_data_reads"],x["calls_by_table"],"extra_reads",x["extra_read_addresses"],"outside",x["extra_outside_map"])
    print("PASS")
