"""Independent arithmetic and actual native data/flow verification, offline VM only."""
import csv, hashlib, json, collections, bisect, re, sys, zipfile
from pathlib import Path
root=Path(sys.argv[1])
source=Path(sys.argv[2])
sha=lambda b:hashlib.sha256(b).hexdigest()
assert sha(source.read_bytes())=="87ad7e33a8ed575811a4f5a6c641c2abc37a485c3100f492a39b3c28154dc689"
pins={"B20":"e211d46693c03002f74ff6abf4e817d5052e3d758e60141bd312881912644c44","B25":"57302f5be00760fae50a1a4e033a19ba7206b0709201f44d5e21f086f4536822","CFAF":"7eba438b820cc14dc31d2b2c44b36c021353f3b859ebb3239bb928cafa862f35"}
def rows(p):
    with p.open() as f:return list(csv.DictReader(f,delimiter=";"))
def n(x,k):return int(x[k])
def hx(x):return int(x,16)
def bracket(k,x):
    if x<=k[0]:return 0,0,1
    if x>=k[-1]:return len(k)-1,0,1
    i=bisect.bisect_right(k,x)-1
    return i,x-k[i],k[i+1]-k[i]
def lerp(a,b,num,den):
    q=(b-a)*num
    return a+(abs(q)//den if q>=0 else -(abs(q)//den))
def span(rom,h,count):
    cur=h;axes=[]
    for _ in range(count):
        reg=rom[cur-0x8000];k=rom[cur-0x8000+1]
        delta=rom[cur-0x8000+2:cur-0x8000+2+k]
        knots=[256-sum(delta[i:]) for i in range(k)]
        assert k>0 and all(0<=x<=255 for x in knots) and all(a<b for a,b in zip(knots,knots[1:]))
        axes.append((reg,knots));cur+=k+2
    return axes,cur
result={"scope":"VERIFIED_VM_ONLY","variants":{}}
with zipfile.ZipFile(source) as z:
    assert z.testzip() is None
    for v,pin in pins.items():
        rom=z.read(v+".bin");assert sha(rom)==pin
        def byte(a):assert 0x8000<=a<=0xffff;return rom[a-0x8000]
        def word(a):return byte(a)+256*byte(a+1)
        d=root/v/"observer";base=root/v/"control";flow=root/v/"flow"
        calls=rows(d/"map_calls.csv");reads=rows(d/"map_data_reads.csv")
        grouped=collections.defaultdict(list)
        for x in reads:grouped[n(x,"id")].append(x)
        assert [n(x,"id") for x in calls]==list(range(1,len(calls)+1))
        assert set(grouped)==set(range(1,len(calls)+1))
        stats=collections.defaultdict(list);witness=[];incomplete=[];extra=0
        for c in calls:
            cid=n(c,"id");rr=grouped[cid]
            t0,t1,t2=[n(c,k) for k in ("call_tick","entry_tick","return_tick")]
            assert t0<t1<=t2 and all(t1<=n(x,"tick")<=t2 for x in rr)
            for x in rr:
                addr=hx(x["address"])
                if addr>=0x8000:assert n(x,"raw")==byte(addr)
            if c["status"]!="RETURNED":
                assert c["status"]=="INCOMPLETE";incomplete.append(cid);continue
            desc=hx(c["descriptor_addr"]);raw=hx(c["descriptor_raw"]);cat=hx(c["catalog_base"])
            assert cat==0xf8ce and word(desc)==raw and not raw&0x8000
            slot=cat+(raw&0x1ffe);h=word(slot)
            def actualword(pc,a):
                q=[x for x in rr if x["pc"]==pc and hx(x["address"]) in (a,a+1)]
                assert [hx(x["address"]) for x in q]==[a,a+1]
                return n(q[0],"raw")+256*n(q[1],"raw")
            assert actualword("3640",desc)==raw and actualword("3657",slot)==h
            ax,body=span(rom,h,2 if raw&0x2000 else 1)
            samples=[];positions=[]
            for reg,knots in ax:
                q=[x for x in rr if x["pc"]=="36a9" and hx(x["address"])==reg]
                assert len(q)==1
                x=n(q[0],"raw");positions.append(bracket(knots,x))
                samples.append({"register":f"{reg:02X}","raw":x,"tick":n(q[0],"tick")})
            width=len(ax[1][1]) if len(ax)==2 else 1;used=set()
            def cell(i,j):
                a=body+i*width+j;used.add(a);return byte(a)*256
            def inner(i):
                if len(ax)==1:return cell(i,0)
                j,num,den=positions[1];a=cell(i,j)
                return lerp(a,cell(i,j+1),num,den) if num else a
            i,num,den=positions[0];a=inner(i)
            pred=lerp(a,inner(i+1),num,den) if num else a
            assert pred==n(c,"result_raw"),(v,cid,pred,c["result_raw"])
            readset={hx(x["address"]) for x in rr if x["pc"] in ("36f0","36fc","3703","3710","3722")}
            assert used<=readset and all(body<=a<body+len(ax[0][1])*width for a in readset)
            extra+=len(readset-used)
            stats[f"{desc:04X}/{h:04X}"].append(pred)
            witness.append(dict(id=cid,descriptor=f"{desc:04X}",table=f"{h:04X}",call_tick=t0,return_tick=t2,result=pred,axes=samples,contributing_cells=[f"{a:04X}" for a in sorted(used)]))
        g=rows(flow/"ignition_flow.csv")
        bypc=collections.defaultdict(list)
        for x in g:bypc[x["pc"]].append(x)
        gates=bypc["a306"];branches=bypc["a30b"];ad=bypc["a386"]
        assert len(gates)==len(branches)==len(ad)
        for a,b in zip(gates,branches):
            assert a["next"]=="a30b" and n(a,"end_tick")<=n(b,"start_tick")
            assert (n(a,"pre4498")==0)==(b["next"]=="a32f")
            assert b["next"] in ("a32f","a30d")
        for x in ad:assert n(x,"postAD")==n(x,"pre20")&255
        m1=[x for x in witness if x["descriptor"]=="825C"];m2=[x for x in witness if x["descriptor"]=="825E"]
        mul=bypc["a323"];save=bypc["a314"];get=bypc["a327"];add=bypc["a32c"]
        assert len(m1)==len(m2)==len(mul)==len(save)==len(get)==len(add)==sum(b["next"]=="a30d" for b in branches)
        for a,b,c,d1,e,f in zip(m1,m2,save,mul,get,add):
            assert a["return_tick"]<=n(c,"start_tick")<b["call_tick"]<b["return_tick"]<=n(d1,"start_tick")
            assert n(c,"post1c")&255==a["result"]>>8
            assert n(d1,"pre1c")&255==a["result"]>>8 and n(d1,"pre48")>>8==b["result"]>>8
            assert n(d1,"post48")==((a["result"]>>8)*(b["result"]>>8))
            assert n(e,"post1c")==n(d1,"post48")>>8
            assert n(f,"post20")==(n(f,"pre20")+n(e,"post1c"))&65535
        assert all(n(x,"pre20")==n(x,"post20") for x in add)
        assert all(n(x,"postAD")==92 for x in ad)
        common={}
        for f in base.iterdir():
            hashes=[sha(p.read_bytes()) for p in (f,root/v/"observer"/f.name,root/v/"flow"/f.name)]
            assert len(set(hashes))==1;common[f.name]=hashes[0]
        assert len(common)==18
        log=(base/"summary.txt").read_text()
        assert all(s in log for s in ("status=complete","ROM_check=PASS","events=8190/8190","resets=0","watchdog=0","HSI_lost=0","HSO_overwrite=0","overruns=0","collisions=0"))
        steps=int(re.search(r"steps=(\d+)",log)[1])
        result["variants"][v]=dict(rom_sha256=pin,steps_per_run=steps,completed_calls=len(witness),incomplete=incomplete,read_rows=len(reads),extra_cell_reads=extra,gate_count=len(gates),gate_range=[min(n(x,"pre4498") for x in gates),max(n(x,"pre4498") for x in gates)],correction_count=len(add),nonzero_correction=0,AD_raw=92,map_stats={k:dict(count=len(a),min=min(a),max=max(a),distinct=len(set(a))) for k,a in stats.items()},common_output_sha256=common,selected_trace_sha256={"map_calls.csv":sha((root/v/"observer/map_calls.csv").read_bytes()),"map_data_reads.csv":sha((root/v/"observer/map_data_reads.csv").read_bytes()),"ignition_flow.csv":sha((root/v/"flow/ignition_flow.csv").read_bytes())},witnesses=witness)
result["total_steps"]=3*sum(x["steps_per_run"] for x in result["variants"].values())
result["complete_calls"]=sum(x["completed_calls"] for x in result["variants"].values())
result["read_rows"]=sum(x["read_rows"] for x in result["variants"].values())
result["gate_checks"]=sum(x["gate_count"] for x in result["variants"].values())
result["zero_corrections"]=sum(x["correction_count"] for x in result["variants"].values())
(root/"report.json").write_text(json.dumps(result,separators=(",",":")))
print(json.dumps({k:v for k,v in result.items() if k!="variants"},indent=2))
for v,x in result["variants"].items():print(v, {k:y for k,y in x.items() if k not in ("witnesses","common_output_sha256","selected_trace_sha256")})
print("PASS")
