#!/usr/bin/env python3
"""Read-only projection from pinned, previously accepted stock B25 captures."""
from pathlib import Path
import argparse, collections, csv, hashlib, io, json, mmap, struct, zipfile

ARCHIVE={
 "cpu53":"118ddb31e46d7c88fab9584283bd88c665482cec3a372de1edb40f6f8999fb05",
 "boot":"c21a25600b0d5ebdec9178b8afe5de103f3ec645ebedbf5bd279a42b72ee157f",
 "union":"691e999c7b89132aeef30b744262013f7cf06c87b8fcda31afff6fc4633b20f8",
 "diag":"ab2e20c57c09225955323bc4ee939b2c2c05970075abbdc54f5c57d8f49e3605",
 "stop":"7f68199d19832d34d62253a2e0f6efd2969fea3b57af4a7adcb7f4f1ce6b3c86",
 "normal":"ce5ac50cb1bfc79bf68eb359c629135ad0fcd5babd9a65390e1da3d38c69328e",
}
ROM="57302f5be00760fae50a1a4e033a19ba7206b0709201f44d5e21f086f4536822"
MASK="5923ed1baf97bf52dcd9b01f62e9414239412af846ad310ae63c539a473e61b8"
WRITES_SHA="378def98b12d1acaa6b3ff10f940d457a131015d2177a681711794fc5bee2bc7"
PTR_SHA="81ee00639e068014aa18ad13aa0fe6988041b6bbc69494f1dd752ddec0b5c620"
MEM=range(0x4000,0x6000)
RF=tuple(range(0x68,0x70))
WORDS=(0x68,0x6a,0x6c,0x6e)
INIT={0x68:0xea00,0x6a:0xeafe,0x6c:0xebfa,0x6e:0xf8ce}
SEQ=tuple(zip((0x2f6b,0x2f74,0x2f79,0x2f7d,0x2f85,0x2f8e,0x2f91,0x2f95),
              (0x69,0x68,0x6b,0x6a,0x6d,0x6c,0x6f,0x6e)))
_PTR=struct.Struct("<QIHHHBBBBBB")
_W=struct.Struct("<IQHHB")
def require(x,msg):
    if not x:raise ValueError(msg)
def sha(b):return hashlib.sha256(b).hexdigest()
def hx(x):return f"{x:04X}"
def canon(x):return (json.dumps(x,indent=2,sort_keys=True,ensure_ascii=True)+"\n").encode()
def regbytes(b):return {a:b[a-0x18] for a in RF}
def words(d):return {hx(a):hx(d[a]+256*d[a+1]) for a in WORDS}
def zip_pin(path,digest):
    with path.open("rb") as f:b=f.read(8*1024*1024+1)
    require(len(b)<=8*1024*1024 and sha(b)==digest,"exact archive SHA "+path.name)
    z=zipfile.ZipFile(io.BytesIO(b))
    require(z.testzip() is None and len(set(z.namelist()))==len(z.namelist()),"archive CRC/roles")
    return z
def pin(path,digest,n):
    with path.open("rb") as f:b=f.read(n+1)
    require(len(b)==n and sha(b)==digest,"exact input "+path.name)
    return b
def member(z,name,inventory,tag):
    b=z.read(name)
    inventory[tag+"/"+name]={"bytes":len(b),"sha256":sha(b)}
    return b
def rows(b,delim=";"):
    return enumerate(csv.DictReader(io.StringIO(b.decode("ascii")),delimiter=delim),2)
def generate_csv(path,columns,data):
    with path.open("x",encoding="utf-8",newline="") as f:
        k=csv.DictWriter(f,fieldnames=columns,lineterminator="\n")
        k.writeheader()
        k.writerows(data)

def pointer_projection(data,start,end):
    require(len(data)==108882*_PTR.size and len(start)==len(end)==8424,"CPU53 exact trace shape")
    rr=list(_PTR.iter_unpack(data))
    d=regbytes(start); last={}
    previous=(-1,-1)
    for no,(t,st,pc,req,a,wide,ph,irq,w,old,v) in enumerate(rr):
        require(t>=previous[0] and st>=previous[1],"RF timestamp order")
        previous=(t,st)
        require(req==a and a in RF and wide in (1,2) and ph==2 and irq==255 and w in (0,1),
                "CPU53 hook field scope")
        require(d[a]==old and (w or old==v),"RF old/read raw state")
        if w:d[a]=v
    require(d==regbytes(end),"RF end snapshot")
    require(words(d)=={hx(a):hx(INIT[a]) for a in WORDS},"RF final group values")
    store=[(i,r) for i,r in enumerate(rr) if r[8] and r[2] in dict(SEQ)]
    require(len(store)==384*len(SEQ),"complete pointer pass count")
    groups=[];readrows=[];trace=[];cold=[];covered={}
    for j in range(0,len(store),8):
        order=j//8+1
        seq=store[j:j+8];lo,hi=seq[0][0],seq[-1][0]
        require(tuple((x[2],x[4]) for _,x in seq)==SEQ,"pointer store order")
        cur=set(i for i,_ in seq)
        altered=sum(x[-2]!=x[-1] for _,x in seq)
        g={"pass":order,"first_record":lo,"last_record":hi,"first_tick":seq[0][1][0],"last_tick":seq[-1][1][0],
           "duration_model_ticks":seq[-1][1][0]-seq[0][1][0],"numeric_bytes_changed":altered,
           "internal_word_reads":0,"mixed_word_provenance_reads":0}
        witnessed=[]
        # Last stores at pass start; selftest stores are separate and must not
        # be labelled as a current 2EF3 pass generation.
        for i in range(0 if j==0 else store[j-1][0]+1,lo):
            x=rr[i]
            if x[8]:last[x[4]]=(i,x[0],x[2],None)
        i=lo
        while i<=hi:
            t,st,pc,req,a,f,ph,irq,w,old,v=rr[i]
            if w:
                require(i in cur,"unexpected RF write inside refresh pass")
                last[a]=(i,t,pc,order);i+=1;continue
            require(i+1<hi and a in WORDS and f==2 and(rr[i+1][:3],rr[i+1][4:9])==
                    ((t,st,pc),(a+1,2,2,255,0)),"RF in-pass word geometry")
            val=v+256*rr[i+1][-1]
            require(val==INIT[a],"numeric pointer change in covered in-flight read")
            origins=[last[x] for x in (a,a+1)]
            cls="".join("C" if o[-1]==order else "P" for o in origins)
            require(all(o[-1] is not None for o in origins),"non-loader origin in watched runtime pass")
            row={"pass":order,"record_low":i,"record_high":i+1,"tick":t,"step":st,"pc":hx(pc),
                 "reg":hx(a),"raw_word":hx(val),"low_record":origins[0][0],"high_record":origins[1][0],
                 "low_tick":origins[0][1],"high_tick":origins[1][1],"low_pc":hx(origins[0][2]),
                 "high_pc":hx(origins[1][2]),"low_pass":origins[0][-1],"high_pass":origins[1][-1],
                 "class_cp_low_high":cls,"group_byte_stores_pending":sum(n>i for n,_ in seq),
                 "observed_irq_metadata":"UNATTRIBUTED"}
            require(row["group_byte_stores_pending"]>0,"read not inside a pending group")
            readrows.append(row);g["internal_word_reads"]+=1;g["mixed_word_provenance_reads"]+=int(cls in ("CP","PC"))
            witnessed.append(row);i+=2
        if witnessed:
            covered[order]=witnessed
            for i in range(lo,hi+1):
                t,st,pc,req,a,width,phase,irq,w,old,v=rr[i]
                trace.append({"pass":order,"record":i,"tick":t,"step":st,"pc":hx(pc),"logical":hx(req),"resolved":hx(a),
                              "width":width,"kind":"W" if w else "R","old_raw":f"{old:02X}","value_raw":f"{v:02X}"})
        groups.append(g)
    require(len(covered)==12 and len(readrows)==30,"expected in-progress coverage")
    classes=collections.Counter(r["class_cp_low_high"] for r in readrows)
    regs=collections.Counter(r["reg"] for r in readrows)
    require(classes=={"CC":21,"PC":5,"PP":4} and regs=={"0068":15,"006A":3,"006C":12},"exact contextual aggregation")
    m6c=[r for r in readrows if r["reg"]=="006C" and r["class_cp_low_high"]=="PC"]
    require([a["pass"] for a in m6c]==[138,174,182,295] and all(a["pc"]=="DAC4" for a in m6c),"RW6C exact mixed-origin passes")
    require(groups[137]["numeric_bytes_changed"]==0 and m6c[0]["tick"]==271796 and m6c[0]["raw_word"]=="EBFA",
            "same-value mixed-origin witness")
    require(not any(g["numeric_bytes_changed"] for g in groups if g["pass"] in covered),"numeric change in an interleaved refresh")
    return groups,readrows,trace,m6c

def boot_marker(b,rom,mask):
    t={int(x["step"]):x for _,x in rows(b,",")}
    m=t[95];a=t[107]
    require((m["pc"],m["ptr"],m["r68"],m["r6a"],m["r6c"],m["r6e"])==("2f62","fde5","0","0","0","0"),"boot marker before data")
    require((a["pc"],a["ptr"],a["r68"],a["r6a"],a["r6c"],a["r6e"])==("2f95","fde5","ea00","eafe","ebfa","f8ce"),"boot group complete followup")
    require(rom[0xfdd6-0x8000:0xfdde-0x8000]==b"\xea\x00\xea\xfe\xeb\xfa\xf8\xce","resident pointer bytes")
    code={"2F62":"c30100441c","2F6B":"c7016900","2F74":"c7016800","2F79":"b31cf36b",
          "2F7D":"b31cf46a","2F85":"c7016d00","2F8E":"c46c1e","2F91":"b31cf76f","2F95":"b31cf86e"}
    for p,v in code.items():
        h=int(p,16)-0x2000
        require(mask[h:h+len(v)//2].hex()==v,"exact mask instruction "+p)
    require(rom[0xdac4-0x8000:0xdac4-0x8000+3].hex()=="646c46","exact RW6C consumer bytes")
    return {"marker":m,"last_pointer_write":a,"nominal_register_words":{hx(k):hx(v) for k,v in INIT.items()},
            "relative_operand_examples":{"RW68":["8FA0 +0xF8","E085 +0x18"],
                "RW6A":["8C93 +0xD8","8C9A +0xD9","E3BB +0xF8"],
                "RW6C":["8CAA +0x0292","DAC4 native word read"],
                "RW6E":["3657 stock map pointer directory"]},
            "rom_resident_pointer_bytes_high_first":"EA00EAFEEBFAF8CE","opcode_prefix_exact":code,"capture_scope":"post-step archived cold model, not a running snapshot"}

def union_footprint(b):
    out={}
    for _,r in rows(b):
        a=int(r["addr"],16)
        require(a in MEM and a not in out,"legacy aggregate exact address")
        out[a]={k:int(v) for k,v in r.items() if k!="addr"}
    require(list(out)==list(MEM),"legacy aggregate table coverage")
    return out

def shutdown_light(b):
    c=collections.defaultdict(collections.Counter); chosen={}; boundaries=[]
    for line,s in enumerate(b.decode("ascii").splitlines(),1):
        x=s.split(";")
        if x[0] in ("STATE","COMPLETE","END"):
            if x[0]!="STATE" or x[2] in ("3b42","3e88"):boundaries.append((line,s))
        if x[0]!="RAM":continue
        _,ts,pc,k,a,v=x
        addr=int(a,16)
        require(addr in MEM and k in ("R","W"),"archived shutdown source range")
        c[addr][k]+=1
        if addr in (0x4000,0x4001,0x4400,0x4401,0x40cc,0x40cd,0x44cc,0x44cd) and pc in ("3b63","3c75","3c7a","3e0f","3e1d"):
            chosen.setdefault(hx(addr),[]).append({"line":line,"tick":int(ts),"pc":pc.upper(),"operation":k,"raw":v.upper()})
    require(set(c)==set(MEM) and all(c[a]["R"]>0 and c[a]["W"]>0 for a in MEM),"accepted shutdown trace coverage shape")
    examples=[]
    for a,lo in ((0x4400,0x4000),(0x44cc,0x40cc)):
        def two(ss,pc,k):
            q=[]
            for aa in (ss,ss+1):
                g=[v for v in chosen[hx(aa)] if v["pc"]==pc and v["operation"]==k]
                require(len(g)==1,"same-run backup selected pair")
                q+=g
            return q
        origin=two(lo,"3C75","R");dest=two(a,"3C7A","W")
        require([v["raw"] for v in origin]==[v["raw"] for v in dest] and origin[0]["tick"]<dest[0]["tick"],
                "copy-shadow evidence in same shutdown capture")
        examples.append({"backup_cpu":hx(a),"lower_source_cpu":hx(lo),"read":origin,"write":dest,
                         "interpretation":"firmware copy offset +0x400; not electrical mirror"})
    return c,chosen,boundaries,examples

def normal_selected(z,inv):
    c=collections.defaultdict(collections.Counter); selected={}
    get=lambda n:member(z,"evidence/A/"+n,inv,"normal")
    map_calls=list(rows(get("map_calls.csv")))
    first=next(int(r["tick"]) for _,r in map_calls if r["phase"]=="STORE_4663")
    for n,address,clock,kind in (("fallback_io.csv","cpu_addr","tick","kind"),
                                ("adc_ram_access.csv","address_hex","cycle","kind")):
        for line,r in rows(get(n)):
            a=int(r[address],16);t=int(r[clock])
            if a not in MEM or t<first:continue
            c[a][r[kind].upper()]+=1
            if t==2909738 and a in (0x44cc,0x44cd):
                selected[hx(a)]={"member":"evidence/A/"+n,"line":line,"record":r}
    # C319 post-instruction value and exact stock store instruction are
    # distinct from the byte-access observer; do not add masked R/W counts.
    st=[(line,r) for line,r in map_calls if r["phase"]=="STORE_4663"]
    needst=(len(st)==98 and all(r["pc"]=="c319" and r["next"]=="c31e" for _,r in st))
    require(needst,"known control consumer store witness")
    for line,r in st:
        if r["call_id"]=="33":selected["4663"]={"member":"evidence/A/map_calls.csv","line":line,"record":r}
    require(len(selected)==3,"normal selected ownership")
    return c,first,selected

def diag_view(z,inv,rawpath):
    get=lambda n:member(z,"agent_online38/run/b25/"+n,inv,"diag")
    life=list(rows(get("lifecycle.csv")))
    opens=[(int(r["cycle"]),int(r["generation"])) for _,r in life if r["event"]=="wake_accepted"]
    closes=[int(r["cycle"]) for _,r in life if r["event"]=="closed"]
    require(len(opens)==3 and len(closes)==2 and [ep for _,ep in opens]==[1,2,3],"archived VM diag phase range")
    edges=[opens[0][0],closes[0],opens[1][0],closes[1],opens[2][0]]
    require(edges==sorted(set(edges)),"diag timestamps monotonic")
    labels=["PRE_FIRST_ACCEPT","ACTIVE_1","BETWEEN_1_2","ACTIVE_2","BETWEEN_2_3","ACTIVE_3"]
    samples={};anchor={}
    ranges=collections.Counter()
    for line,r in rows(get("native_read.csv")):
        a=int(r["address"],16)
        if a not in MEM:continue
        t=int(r["cycle"]);v=int(r["value"],16)
        idx=sum(t>=k for k in edges)
        require(idx in (1,3,5) and a not in samples,"native diagnostic unique true read/epoch")
        samples[a]=(t,v,line,labels[idx]);ranges[labels[idx]]+=1
        if a in (0x4400,0x4401,0x44cc,0x44cd):
            anchor[a]={"member":"native_read.csv","line":line,"tick":t,"raw":f"{v:02X}","phase":labels[idx]}
    require(len(samples)==8121 and len(anchor)==4,"author-native diagnostic coverage")
    holes=set(MEM)-set(samples)
    require(holes==set(range(0x4672,0x46b9)),"known snapshot hole scope")
    refs={};equal_tick={};activity={a:[0]*6 for a in MEM};pc_types={a:0 for a in MEM}
    total=collections.Counter();current=0
    with rawpath.open("rb") as fp:
        with mmap.mmap(fp.fileno(),0,access=mmap.ACCESS_READ) as mm:
            require(len(mm)==113222839 and sha(mm)==WRITES_SHA,"pinned original Online38 stream")
            prev_tick=-1;prior=0
            for s,t,pc,a,v in _W.iter_unpack(mm):
                if s!=prior+1 or t<prev_tick or a not in MEM:raise ValueError("qualified source stream continuity")
                prior=s;prev_tick=t
                while current<5 and t>=edges[current]:current+=1
                activity[a][current]+=1;total[labels[current]]+=1
                if 0x2600<=pc<=0x2fff:pc_types[a]+=1
                if a in anchor:
                    target=anchor[a]["tick"]
                    if t<target:refs[a]={"seq":s,"tick":t,"pc":hx(pc),"raw":f"{v:02X}"}
                    elif t==target:equal_tick[a]=True
            require(prior==6660167 and current==5,"stock diagnostic write source end")
    require(not equal_tick and len(refs)==4,"ambiguous targeted sampled-write order")
    for a,d in anchor.items():
        require(d["raw"]==refs[a]["raw"],"same-run retrospective source read disagreement")
        d["last_observed_write_before_read"]=refs[a]
    require([anchor[k]["raw"] for k in (0x4400,0x4401)]==["E5","FD"]
         and all(anchor[k]["last_observed_write_before_read"]["pc"]=="2F62" for k in (0x4400,0x4401)),
         "same-run descriptor marker provenance in simulated factory diagnosis")
    return samples,activity,pc_types,labels,edges,dict(ranges),dict(total),anchor

def phase_csv(union,normal,normal_mark,diag,shutdown):
    samples,activity,pc_types,names,edges,_,_,_=diag
    for a in MEM:
        d=samples.get(a); o=normal.get(a,{})
        n=int(o.get("R",0))+int(o.get("W",0))
        r={"address":hx(a),"stock_union_read":union[a]["read"],"stock_union_write":union[a]["write"],
           "union_pc2600_2fff_read":union[a]["mask_2600_2fff_read"],"union_pc2600_2fff_write":union[a]["mask_2600_2fff_write"],
           "union_init_read":union[a]["init_read"],"union_init_write":union[a]["init_write"],
           "normal_selected_read":int(o.get("R",0)),"normal_selected_write":int(o.get("W",0)),
           "normal_evidence":"BYTE_ACCESS" if n else ("C319_POST_STORE_WITNESS" if a==0x4663 else "NOT_OBSERVED_BY_SELECTED_WATCHES"),
           "sim_factory_byte_read":1 if d else 0,"sim_factory_read_tick":d[0] if d else "",
           "sim_factory_read_phase":d[-1] if d else "UNKNOWN_IN_UNSAMPLED_WINDOW",
           "full_diag_run_handler_pc_window_writes":pc_types[a]}
        r.update({f"diag_vm_w_{k}":v for k,v in zip(names,activity[a])})
        r.update(shutdown_archived_read=shutdown[a]["R"],shutdown_archived_write=shutdown[a]["W"],
                 qualified_free=False)
        yield r

def perturb_ptr(b,start,end):
    mutants={
       "delete_unchanged_high_store":b[:2360*_PTR.size]+b[2361*_PTR.size:],
       "replace_same_cycle_rf_read_address":b[:],
       "swap_cross_epoch_order":b[:],
       "falsify_read_value":b[:],
    }
    def substitute(k,idx,mod):
        src=bytearray(mutants[k]);o=list(_PTR.unpack_from(src,idx*_PTR.size));mod(o)
        _PTR.pack_into(src,idx*_PTR.size,*o);mutants[k]=bytes(src)
    substitute("replace_same_cycle_rf_read_address",2361,lambda o:o.__setitem__(4,0x6a))
    substitute("swap_cross_epoch_order",2363,lambda o:o.__setitem__(0,271275))
    substitute("falsify_read_value",2361,lambda o:o.__setitem__(10,0xfb))
    out={}
    for name,mut in mutants.items():
        try:pointer_projection(mut,start,end)
        except ValueError as exc:out[name]=str(exc)
        else:raise ValueError("accepted negative: "+name)
    return out

def main():
    p=argparse.ArgumentParser(description=__doc__)
    for k in (*ARCHIVE,"writes","rom","mask","out"):p.add_argument("--"+k,type=Path,required=True)
    a=p.parse_args()
    ze={k:zip_pin(getattr(a,k),v) for k,v in ARCHIVE.items()}
    src={}
    rom=pin(a.rom,ROM,32768);mask=pin(a.mask,MASK,8192)
    b,start,end=[member(ze["cpu53"],"boot/watch/"+n,src,"cpu53") for n in ("ram_access.bin","ram_start.bin","ram_end.bin")]
    require(sha(b)==PTR_SHA,"CPU53 raw member SHA")
    groups,rreads,tr,mixed=pointer_projection(b,start,end)
    cold=boot_marker(member(ze["boot"],"docs_ledger/v32/b25.csv",src,"boot"),rom,mask)
    union=union_footprint(member(ze["union"],"b25/ram_usage.csv",src,"union"))
    sd,ctx,bdy,copy=shutdown_light(member(ze["stop"],"agent_p24_shutdown/valid_b25.log",src,"stop"))
    normal,first,nctx=normal_selected(ze["normal"],src)
    diag=diag_view(ze["diag"],src,a.writes)
    phases=list(phase_csv(union,normal,first,diag,sd))
    negative=perturb_ptr(b,start,end)
    summary={
        "scope":"ARCHIVED_ORIGINAL_STOCK_B25_READ_ONLY_HOST_PROJECTION; ZERO_NEW_VM; NO PHYSICAL",
        "archive_pins":ARCHIVE,"original_rom_sha256":ROM,"original_mask_sha256":MASK,
        "cpu53_watch_projection_sha256":PTR_SHA,"qualified_write_stream_sha256":WRITES_SHA,
        "source_members":src,"phase_clocks":{k:"INDEPENDENT_CAPTURE; MODEL_CLOCK; NEVER JOIN TICKS" for k in ARCHIVE},
        "pointer_groups":len(groups),"byte_records_replayed":len(b)//_PTR.size,
        "group_reads_in_progress":len(rreads),"groups_with_read_in_progress":len(set(r["pass"] for r in rreads)),
        "class_cp_low_high":dict(collections.Counter(r["class_cp_low_high"] for r in rreads)),
        "by_register":dict(collections.Counter(r["reg"] for r in rreads)),
        "new_RW6C_mixed_reads":mixed,"cold_marker":cold,"normal_selected_first_C319_tick":first,
        "normal_explicit_context":nctx,"normal_selected_actual_XRAM_addresses":len(normal),
        "diag_active_edges":diag[4],"diag_phase_labels":diag[3],"diagnostic_unique_byte_reads":len(diag[0]),
        "diag_actual_reads_by_active_phase":diag[5],"qualified_writes_by_observed_phase":diag[6],
        "diagnostic_same_run_anchor_byte_provenance":{hx(k):r for k,r in diag[7].items()},
        "diag_unobserved_read_interval_inclusive":["4672","46B8"],
        "shutdown_existing_bounds":bdy,"shutdown_context_preserved":ctx,"shutdown_selected_copy_role":copy,
        "model_cpu_address_decode":"CPU53 observed mirror mask 8191; logical resolved addresses in evidence, no physical alias probe",
        "verified_free_addresses":0,"unknowns":["physical SRAM decode and timing","actual IRQ attribution inside loader gaps",
            "numeric pointer tear with changed RAW","RW68/6A/lower register activity at shutdown beyond logged fields",
            "operating regimes outside covered captures"],
        "negative_rejections":negative,
    }
    a.out.mkdir(exist_ok=False)
    generate_csv(a.out/"group_refreshes.csv",list(groups[0]),groups)
    generate_csv(a.out/"in_flight_word_reads.csv",list(rreads[0]),rreads)
    generate_csv(a.out/"in_flight_source_rows.csv",list(tr[0]),tr)
    generate_csv(a.out/"b25_phase_ownership.csv",list(phases[0]),phases)
    (a.out/"witness.json").write_bytes(canon(summary))
    for msg,n in [("pointer byte records replayed",len(b)//_PTR.size),("exact pointer refresh passes",len(groups)),
        ("in-progress full-word reads",len(rreads)),("actual runtime RW6C mixed provenance reads",len(mixed)),
        ("phase-specific address rows",len(phases)),("diagnosis original stock native reads",len(diag[0])),
        ("raw qualified writes source checked",sum(diag[6].values())),("reject corrupt pointer traces",len(negative))]:
        print("PASS",n,msg)
    print("NO NEW VM; no writes to firmware/SRAM; no physical inference from archive coverage")
if __name__=="__main__":main()

