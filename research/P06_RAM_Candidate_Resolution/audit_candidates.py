#!/usr/bin/env python3
"""Read-only KB44 candidate resolution; no VM, physical access or write commands."""
import argparse,bisect,csv,hashlib,io,json,sqlite3,zipfile
from pathlib import Path
from collections import Counter
PINS={
"tracer":("Motronic_405_P04_Active_Calibration_Tracer_v1.zip","fc5bdacafa112e125cfa985f4554761a1dc09e972438eb279ce96ee32d188d76"),
"adapter":("Motronic_P04_Active_Map_Context_Adapter_v1.zip","a50284d069931daed189b05a4c82b2e62c28d6538cc7e4adafb4c6994c05d3b6"),
"scenario":("Motronic_405_P01_WinScenario64_Offline.zip","10b0eb1e6cde86ce61bca237fd8e26301cbdc90a3cec8e9836072940e065f3b2"),
}
ROMS={"B20":(14,"e211d46693c03002f74ff6abf4e817d5052e3d758e60141bd312881912644c44"),"B25":(15,"57302f5be00760fae50a1a4e033a19ba7206b0709201f44d5e21f086f4536822"),"CFAF":(16,"7eba438b820cc14dc31d2b2c44b36c021353f3b859ebb3239bb928cafa862f35")}
DB_SHA="d95cf9e9c768a7a85798f5c9a89ca834870e6270599c196945c62e8862577909"
def sha(b):return hashlib.sha256(b).hexdigest()
def file_sha(p):
    h=hashlib.sha256()
    with p.open("rb") as f:
        for b in iter(lambda:f.read(1048576),b""):h.update(b)
    return h.hexdigest()
def require(ok,msg):
    if not ok:raise ValueError(msg)
def rows(b,sep=";"):return list(csv.DictReader(io.StringIO(b.decode("utf-8-sig")),delimiter=sep))
def csvout(p,data):
    with p.open("w",encoding="utf-8",newline="") as f:
        w=csv.DictWriter(f,fieldnames=list(data[0]));w.writeheader();w.writerows(data)
def main(inp,db,out):
    out.mkdir(parents=True,exist_ok=True)
    require(file_sha(db)==DB_SHA,"KB44 SHA")
    c=sqlite3.connect(db.resolve().as_uri()+"?mode=ro&immutable=1",uri=True)
    z={}
    for k,(n,h) in PINS.items():
        p=inp/n;require(file_sha(p)==h,"source SHA "+k);z[k]=zipfile.ZipFile(p)
        require(z[k].testzip() is None,"CRC "+k)
        if "SHA256SUMS" in z[k].namelist():
            for line in z[k].read("SHA256SUMS").decode().splitlines():
                h,n=line.split("  ",1);require(sha(z[k].read(n))==h,"member SHA "+n)
    rom={}
    for v,(sid,h) in ROMS.items():
        b,stored=c.execute("SELECT content,sha256 FROM sources WHERE id=?",(sid,)).fetchone()
        require(sha(b)==stored==h and len(b)==32768,"ROM "+v);rom[v]=b
    # KB disassembly is an existing decoder result; verify raw instruction bytes against each variant.
    pcs=set(r[0] for r in c.execute("select instruction from memory_refs where address in (0x4526,0x4528)"))
    pcs.update(r[0] for r in c.execute("select address from instructions where upper(assembly) like '%RC2%' and upper(assembly) not like 'SKIP%'"))
    pcs.update(r[0] for r in c.execute("select address from instructions where address between 0x934D and 0x9382 or address between 0xBCF7 and 0xBD2A or address between 0xCB87 and 0xCBB3 or address between 0xCCF4 and 0xCD49"))
    stat=[]
    for pc in sorted(pcs):
        b,asm=c.execute("select bytes,assembly from instructions where address=?",(pc,)).fetchone()
        for v,data in rom.items():
            raw=data[pc-0x8000:pc-0x8000+len(b)]
            require(raw==b, f"opcode {pc:04X} {v}")
            stat.append({"rom":v,"rom_sha256":ROMS[v][1],"pc":f"{pc:04X}","bytes_hex":b.hex().upper(),"kb44_assembly":asm,"kind":"STATIC_BYTE_MATCH_NOT_EXECUTION"})
    csvout(out/"opcode_witnesses.csv",stat)
    # Original tracer witnesses + separate adapter. No inference of a bus write at the observer tick.
    a=json.loads(z["tracer"].read("active_maps.json"))
    b25=json.loads(z["adapter"].read("B25.json"))
    store=[]
    for v,m in a["variants"].items():
        require(m["rom_sha256"]==ROMS[v][1],"variant ROM")
        member=f"raw/{v}/maps.csv"; raw=z["tracer"].read(member); mh=sha(raw)
        calls={int(r["id"]):r for r in rows(z["tracer"].read(f"raw/{v}/map_calls.csv"))}
        mp=rows(raw); pubs=[(i,r) for i,r in enumerate(mp,2) if r["kind"]=="filter_store_4528"]
        filtered=[q for q in m["calls"] if q["table"]=="F8C4"]
        require(len(filtered)==len(pubs),"count")
        for j,(q,(line,r)) in enumerate(zip(filtered,pubs)):
            call=calls[q["id"]];t=int(r["cycle"]);prev=mp[line-3]
            require(int(call["return_tick"])==q["return_tick"] and int(call["result_raw"])==q["result"],"map_calls")
            require(prev["kind"]=="table_read_f8c4" and int(prev["cycle"])==q["consumer_observed_tick"],"consumer")
            require(int(prev["result_q8_8"])==int(r["result_q8_8"])==q["result"] and r["pc"]=="937d","store")
            require(q["consumer_observed_tick"]<t and (j+1==len(filtered) or t<filtered[j+1]["call_tick"]),"ordering")
            if v=="B25":
                ad=b25["filter_store_context"][j]
                require((ad["call_id"],ad["line"],ad["store_instruction_start_tick"],ad["map_raw"],ad["post_instruction_4528_raw"])==(q["id"],line,t,q["result"],int(r["consumer_before_or_after"])),"adapter mismatch")
            store.append({"variant":v,"rom_sha256":m["rom_sha256"],"run_id":m["run_id"],"archive_sha256":PINS["tracer"][1],"member":member,"member_sha256":mh,"line":line,"call_id":q["id"],"map_return_tick":q["return_tick"],"consumer_tick":q["consumer_observed_tick"],"store_pc":"937D","instruction_start_tick":t,"map_raw_q8_8":q["result"],"target_high_word_static":(q["result"]&0xFF00)|0x80,"4528_post_raw":int(r["consumer_before_or_after"]),"4526_same_event_raw":"UNKNOWN","quality":"POST_INSTRUCTION_RAW_AT_START_TICK_NOT_BUS_WRITE"})
    csvout(out/"filter_store_witnesses.csv",store)
    # Paired snapshot analysis: 4526 low word and 4528 high word form a single 32-bit state.
    # C2 XOR localizes bits; identical brackets only provide observed context, not continuous proof.
    trace={};ident={}
    for k in ("base","adc","rpm"):
        env=json.loads(z["scenario"].read(f"WinScenario64/examples/ARCHIVE_{k}.m405.json"))
        m=env["manifest"];raw=env["files"]["trace.csv"].encode()
        require(sha(raw)==m["files"]["trace.csv"]["sha256"],"trace pin")
        require(m["inputs_sha256"]["rom"]==ROMS["B25"][1],"trace ROM")
        trace[k]=rows(raw);ident[k]=sha(raw)
        require(len({int(r["cycles"]) for r in trace[k]})==len(trace[k]),"duplicate tick")
    def val(r):return (int(r["4528"])<<16)|int(r["4526"])
    base=trace["base"]; ticks=[int(r["cycles"]) for r in base]
    require(ticks==sorted(ticks),"tick ordering")
    comp=[];contrasts=[]
    for k in ("adc","rpm"):
        counts=Counter();xbits=Counter();xmask=Counter()
        for i,r in enumerate(trace[k],2):
            t=int(r["cycles"])
            if not 18000000<=t<36000000:continue
            j=bisect.bisect_left(ticks,t)
            if j<len(ticks) and ticks[j]==t:l=h=j
            elif 0<j<len(ticks):l=j-1;h=j
            else:counts["no_bracket"]+=1;continue
            if ticks[h]-ticks[l]>16100:counts["no_bracket"]+=1;continue
            L,H=base[l],base[h]
            if val(L)==val(H):
                d=val(r)-val(L);counts["state_comparable"]+=1;counts["state_diff"]+=bool(d)
            else:d=None;counts["state_ambiguous"]+=1
            if int(L["C2"])==int(H["C2"]):
                x=int(r["C2"])^int(L["C2"]);counts["c2_comparable"]+=1;counts["c2_diff"]+=bool(x);xmask[x]+=1
                for bit in range(8):xbits[bit]+=bool(x&(1<<bit))
            else:x=None;counts["c2_ambiguous"]+=1
            if d is not None or x is not None:
                comp.append({"scenario":k,"rom_sha256":ROMS["B25"][1],"treatment_trace_sha256":ident[k],"control_trace_sha256":ident["base"],"treatment_line":i,"treatment_tick":t,"control_before_line":l+2,"control_before_tick":ticks[l],"control_after_line":h+2,"control_after_tick":ticks[h],"treatment_state_u32":val(r),"control_state_u32":val(L) if d is not None else "UNKNOWN","difference_u32":d if d is not None else "UNKNOWN","treatment_C2":r["C2"],"control_C2":L["C2"] if x is not None else "UNKNOWN","C2_xor":f"{x:02X}" if x is not None else "UNKNOWN","scope":"PASSIVE_SNAPSHOTS_BRACKET_NOT_CAUSAL"})
        contrasts.append({"scenario":k,"counts":dict(counts),"c2_bit_differences":dict(xbits),"c2_xor_histogram":{f"{x:02X}":v for x,v in sorted(xmask.items())}})
    csvout(out/"paired_state_contrasts.csv",comp)
    report={"status":"PASS","db_sha":DB_SHA,"inputs":{k:v[1] for k,v in PINS.items()},"static_distinct_pcs":len(pcs),"opcode_matches":len(stat),"filter_stores":dict(Counter(r["variant"] for r in store)),"adapter_B25_matches":len(b25["filter_store_context"]),"paired_state_comparisons":len(comp),"contrasts":contrasts,"new_vm_runs":0,"canonical_rows_added":0,"limits":"Static word-pair recurrence, not independently reconstructed full dynamic state at every filter store. C2 actual firmware access timestamps unavailable in this package. Physical units unknown."}
    (out/"result.json").write_text(json.dumps(report,indent=2)+"\n",encoding="utf-8")
    require(file_sha(db)==DB_SHA,"KB44 changed")
    return report
if __name__=="__main__":
    q=argparse.ArgumentParser();q.add_argument("inputs",type=Path);q.add_argument("db",type=Path);q.add_argument("out",type=Path)
    args=q.parse_args();print(json.dumps(main(args.inputs,args.db,args.out),indent=2))
