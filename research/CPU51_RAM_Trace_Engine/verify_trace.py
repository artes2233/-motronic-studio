#!/usr/bin/env python3
"""Verify byte-level RAM records; query last in-window writer (not causal taint)."""
import argparse,csv,hashlib,struct,zipfile,collections,json
from pathlib import Path
S=struct.Struct("<QIHHHBBBBBB")
def digest(b):return hashlib.sha256(b).hexdigest()
def offset(a):
    if 0x18<=a<0x100:return a-0x18
    if 0x4000<=a<0x6000:return 0xe8+a-0x4000
    raise ValueError(f"not tracked: {a:04X}")
def records(blob):
    if len(blob)%S.size or len(blob)>16*1024*1024:raise ValueError("record size/cap")
    return list(S.iter_unpack(blob))
def verify(root,run,archive,emit=True,blob_override=None):
    p=root/run
    start=(p/"ram_start.bin").read_bytes(); end=(p/"ram_end.bin").read_bytes()
    assert len(start)==len(end)==0x20e8
    boundaries=list(csv.DictReader((p/"ram_window.csv").open(),delimiter=";"))
    assert [r["boundary"] for r in boundaries]==["start","end"]
    st,et=[int(r["step"]) for r in boundaries]; lo,hi=[int(r["tick"]) for r in boundaries]
    assert all(int(r["mirror_mask"])==8191 for r in boundaries)
    blob=(p/"ram_access.bin").read_bytes() if blob_override is None else blob_override
    rr=records(blob);assert len(rr)==int(boundaries[1]["records"])
    mem=bytearray(start);last={};stats=collections.Counter();pcs=collections.Counter(); links=[]
    watch={0x6a:2,0x8c:2,0x457c:2,0x44d8:2,0x4472:2,0xd2:1}
    targets={a+i for a,w in watch.items() for i in range(w)}
    prev=(lo,st); selected=[]; paired=[]; index=0
    # verify all records, including unchanged writes; no invented pre-window writer.
    for n,r in enumerate(rr):
        t,s,pc,req,a,w,phase,irq,wr,old,v=r
        assert lo<=t<=hi and st<=s<et and (t,s)>=prev
        prev=(t,s)
        assert phase in (1,2) and (irq<16 if phase==1 else irq==255)
        assert w in (1,2) and wr in (0,1)
        assert a==req # full 8K mapping for these exact runs
        j=offset(a);assert mem[j]==old,(run,n,hex(a),mem[j],old)
        stats["writes" if wr else "reads"]+=1
        stats["irq_entry_bytes" if phase==1 else "instruction_bytes"]+=1
        if wr:
            stats["unchanged_writes" if old==v else "changed_writes"]+=1
            mem[j]=v;last[a]=n
        else:
            assert old==v
            stats["read_with_window_writer" if a in last else "read_writer_unknown"]+=1
            if a in targets:
                q=last.get(a);src=rr[q] if q is not None else None
                links.append([n,t,s,f"{pc:04X}",f"{a:04X}",v,q if q is not None else "",src[0] if src else "",f"{src[2]:04X}" if src else "",src[6] if src else "", "EXACT_BYTE_LAST_WRITE" if src else "UNKNOWN_BEFORE_WINDOW"])
        pcs[(phase,pc,wr)]+=1
    assert mem==end
    # independent logical word pairing; no cross-instruction/IRQ grouping.
    while index<len(rr):
        r=rr[index];t,s,pc,req,a,w,phase,irq,wr,old,v=r
        if w==2:
            q=rr[index+1];assert q[:3]==r[:3] and q[3]==req+1 and q[4]==a+1 and q[5:9]==r[5:9] and a%2==0
            ov=old+256*q[9];nv=v+256*q[10];stats["word_operations"]+=1
            if a in watch and wr: paired.append([index,t,s,f"{pc:04X}",phase,f"{a:04X}",2,ov,nv])
            index+=2
        else:
            stats["byte_operations"]+=1
            if a in watch and wr: paired.append([index,t,s,f"{pc:04X}",phase,f"{a:04X}",1,old,v])
            index+=1
    # Exact prior archive regression, independent of snapshot reconstruction.
    names=["diagnostics.csv","engine_status.csv","exchange.csv","summary.txt","maps.csv","trace.csv","bus_outputs.csv","speed.csv","adc_conversions.csv"]
    for name in names:assert (p/name).read_bytes()==archive.read(f"{run}/{name}"),name
    # Independent comparison of passive archived RAM at each sampled step in window.
    watch_fields={"D2":(0xd2,1),"D4":(0xd4,1),"D5":(0xd5,1),"CB":(0xcb,1),"CD":(0xcd,1),"R8C":(0x8c,2),"4006":(0x4006,1),"44CC":(0x44cc,2),"457C":(0x457c,2),"44D0":(0x44d0,2),"44DE":(0x44de,2),"4114":(0x4114,2),"4643":(0x4643,1),"R68":(0x68,2),"B6":(0xb6,1),"B7":(0xb7,1),"C1":(0xc1,1),"C2":(0xc2,1),"4472":(0x4472,2),"44CE":(0x44ce,2),"44D8":(0x44d8,2),"4649":(0x4649,1),"A8":(0xa8,1),"A9":(0xa9,1),"400E":(0x400e,1),"46CE":(0x46ce,1),"4526":(0x4526,2),"4528":(0x4528,2),"452A":(0x452a,2),"452C":(0x452c,2)}
    mem=bytearray(start);i=0
    for row in csv.DictReader(archive.read(f"{run}/trace.csv").decode().splitlines(),delimiter=";"):
        step=int(row["step"])
        if not st<=step<et:continue
        while i<len(rr) and rr[i][1]<step:
            q=rr[i]
            if q[8]:mem[offset(q[4])]=q[10]
            i+=1
        for name,(a,width) in watch_fields.items():
            k=offset(a);assert int.from_bytes(mem[k:k+width],"little")==int(row[name]),(run,step,name)
            stats["passive_field_matches"]+=1
        stats["passive_rows"]+=1
    if emit:
        def write(name,header,rows):
            with (p/name).open("w",newline="") as f:
                w=csv.writer(f);w.writerow(header);w.writerows(rows)
        write("target_writes.csv",["record_index","tick","step","pc","phase","address","width","old_raw","new_raw"],paired)
        write("target_read_writers.csv",["record_index","tick","step","pc","address","raw_byte","writer_index","writer_tick","writer_pc","writer_phase","status"],links)
        write("access_pc_counts.csv",["phase","pc","write","byte_count"],[[a,f"{b:04X}",c,n] for (a,b,c),n in sorted(pcs.items())])
    return dict(stats,records=len(rr),start_tick=lo,end_tick=hi,start_step=st,end_step=et,distinct_addresses=len({r[4] for r in rr}),archive_files_exact=len(names),trace_sha256=digest(blob),start_sha256=digest(start),end_sha256=digest(end),scenario_sha256=digest((root/(run+"_scenario.csv")).read_bytes()))
def query(root,run,addr,limit):
    rr=records((root/run/"ram_access.bin").read_bytes())
    last=None;nout=0
    for n,r in enumerate(rr):
        if r[4]!=addr:continue
        if r[8]:last=n
        else:
            print(json.dumps({"record":n,"tick":r[0],"pc":f"{r[2]:04X}","phase":r[6],"value":r[10],"last_writer":None if last is None else {"record":last,"tick":rr[last][0],"pc":f"{rr[last][2]:04X}","phase":rr[last][6]}}))
            nout+=1
            if nout>=limit:break
if __name__=="__main__":
    a=argparse.ArgumentParser();a.add_argument("root",type=Path);a.add_argument("--archive",type=Path);a.add_argument("--query");a.add_argument("--run",choices=["base","adc"],default="adc");a.add_argument("--limit",type=int,default=20)
    args=a.parse_args()
    if args.query:query(args.root,args.run,int(args.query,16),args.limit)
    else:
        assert args.archive and digest(args.archive.read_bytes())=="d11b96cbc2e2659720b7ac1aee0a4ba4c6e2e5ec7e9fea2e169127f889096286"
        with zipfile.ZipFile(args.archive) as z:
            assert z.testzip() is None
            result={run:verify(args.root,run,z) for run in ("base","adc")}
            blob=bytearray((args.root/"adc"/"ram_access.bin").read_bytes());blob[22]^=1
            for test,modified in [("corrupt_old_raw",blob),("truncated",blob[:-1])]:
                try:verify(args.root,"adc",z,False,modified)
                except (AssertionError,ValueError,IndexError):result[test]="REJECTED"
                else:raise RuntimeError("negative test failed")
            print(json.dumps(result,indent=2))
