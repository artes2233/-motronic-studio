#!/usr/bin/env python3
"""Reconstruct the pointer group from already-sealed stock evidence. No VM, devices or write paths."""
import argparse, csv, hashlib, io, json, mmap, re, struct, zipfile
from collections import Counter
from pathlib import Path

RELEASE = ("Motronic_405_SRAM_Ownership_Pointer_Refresh_Witness_v1.zip",
           "404f04396da6d0143e386531b035eec811d9e9155443e6f5869c36af406cb918")
CPU = ("Motronic_405_CPU53_Word_Provenance_RW6A.zip",
       "118ddb31e46d7c88fab9584283bd88c665482cec3a372de1edb40f6f8999fb05")
BOOT = ("Motronic_405_Document_Audit_v32.zip", "c21a25600b0d5ebdec9178b8afe5de103f3ec645ebedbf5bd279a42b72ee157f")
STOP = ("Motronic_405_P05_Stock_Shutdown_XRAM_8192.zip",
        "7f68199d19832d34d62253a2e0f6efd2969fea3b57af4a7adcb7f4f1ce6b3c86")
DIAG = ("Motronic_405_Online38_Qualified_Write_Continuity.zip",
        "ab2e20c57c09225955323bc4ee939b2c2c05970075abbdc54f5c57d8f49e3605")
ROM = "57302f5be00760fae50a1a4e033a19ba7206b0709201f44d5e21f086f4536822"
MASK = "5923ed1baf97bf52dcd9b01f62e9414239412af846ad310ae63c539a473e61b8"
TRACE = "81ee00639e068014aa18ad13aa0fe6988041b6bbc69494f1dd752ddec0b5c620"
SCE = "86f955220e8755488cc237c6e5392763c8af954d198df59e19954870ff4fa93a"
WR = "378def98b12d1acaa6b3ff10f940d457a131015d2177a681711794fc5bee2bc7"
# (PC, RF byte, literal opcode fragment); the source watches selected resolved RF bytes only.
LOADER = ((0x2F6B, 0x69, "c7016900"), (0x2F74, 0x68, "c7016800"),
          (0x2F79, 0x6B, "b31cf36b"), (0x2F7D, 0x6A, "b31cf46a"),
          (0x2F85, 0x6D, "c7016d00"), (0x2F8E, 0x6C, "c46c1e"),
          (0x2F91, 0x6F, "b31cf76f"), (0x2F95, 0x6E, "b31cf86e"))
CONSUMERS = {0xDAC4: (0x6C, "646c46"), 0xE085: (0x68, "8b681840"),
             0xE271: (0x68, "4f6916008c"), 0xE2A6: (0x68, "9b696100cc"),
             0xE3BB: (0x6A, "9b6bf8003a"), 0xE4C9: (0x68, "8b691a0042"),
             0xE721: (0x68, "a36908003c")}
NOMINAL = {0x68: 0xEA00, 0x6A: 0xEAFE, 0x6C: 0xEBFA, 0x6E: 0xF8CE}
RF = bytes(range(0x68, 0x70))
MARKER = "c30100441c"
REC = struct.Struct("<QIHHH6B")
RAW_WRITE = struct.Struct("<IQHHB")

def need(ok, reason):
    if not ok:
        raise ValueError(reason)

def sha(data):
    return hashlib.sha256(data).hexdigest()

def open_pinned(base, spec):
    name, digest = spec
    data = (base/name).read_bytes()
    need(sha(data)==digest, "PIN "+name)
    z = zipfile.ZipFile(io.BytesIO(data))
    files = [n for n in z.namelist() if not n.endswith('/')]
    need(z.testzip() is None and len(files)==len(set(files)), "ARCHIVE roles/CRC")
    return z

def manifest(z, name):
    rows = [line.split("  ",1) for line in z.read(name).decode("ascii").splitlines()]
    need(all(sha(z.read(n))==h for h,n in rows), "PACKED MEMBER checksum")
    need(set(n for _,n in rows)==set(z.namelist())-{name} and len(rows)==len(z.namelist())-1, "PACKED MEMBER coverage")
    return len(rows)

def csv_rows(data, delim=","):
    return list(csv.DictReader(io.StringIO(data.decode("ascii")), delimiter=delim))

def prefix(img, base, pc, expect):
    return img[pc-base:pc-base+len(expect)//2].hex()==expect

def validate_profile(rom, mask):
    need(len(rom)==32768 and sha(rom)==ROM and len(mask)==8192 and sha(mask)==MASK, "ORIGINAL PROFILE")
    need(bytes(rom[0xFDD6-0x8000:0xFDDE-0x8000])==bytes.fromhex("ea00eafeebfaf8ce"), "ROM resident pointer bytes")
    need(all(prefix(mask, 0x2000, pc, frag) for pc, _, frag in LOADER)
         and prefix(mask,0x2000,0x2F62,MARKER), "STOCK mask loader PC")
    need(all(prefix(rom, 0x8000, pc, frag) for pc, (_,frag) in CONSUMERS.items()), "STOCK reader PC")

def h4(n): return f"{n:04X}"
def h2(n): return f"{n:02X}"

def verify_successor_records(raw, start, end):
    """Single-pass transducer, independent of author tables. last[] includes equal-value stores."""
    need(len(raw)%REC.size==0 and len(start)==len(end)==8424, "RF exact binary slots")
    saved = {a:start[a-0x18] for a in RF}
    latest = {}
    pos = 0                         # Number of stores already emitted in an open invocation.
    gen = 0
    previous = (-1,-1)
    groups = []
    reads = []
    source_rows = []
    rowset = []
    group_reads = []
    pending_pair = None
    for idx,row in enumerate(REC.iter_unpack(raw)):
        t,step,pc,logical,a,width,phase,irq,w,old,v = row
        need(t>=previous[0] and step>=previous[1], "RF chronological order")
        previous = t,step
        need(a in RF and logical==a and phase==2 and irq==255 and width in (1,2) and w in (0,1), "RF scope")
        need(old==saved[a] and (w or v==old), "RF native prior raw")
        known = next((j for j,(p,_,_) in enumerate(LOADER) if p==pc),None) if w else None
        if known==0:
            need(pos==0 and pending_pair is None and not rowset, "RF sequence incomplete before next group")
            gen += 1
            first = (idx,t)
            group_reads = []
            num_changes = 0
        if w:
            if pos or known is not None:
                need(pending_pair is None and pos==known and a==LOADER[pos][1] and width==1, "RF loader store sequence")
                pos += 1
                num_changes += old!=v
            saved[a] = v
            latest[a]=(idx,t,pc,gen if known is not None else None)
        elif pos:
            need(width==2 and pc in CONSUMERS, "RF in-flight reader instruction")
            if pending_pair is None:
                need(a==CONSUMERS[pc][0], "RF word low address")
                pending_pair = (idx,t,step,pc,a,v)
            else:
                i,pt,ps,pp,reg,low = pending_pair
                need((i+1,pt,ps,pp,reg+1)==(idx,t,step,pc,a), "RF word pair source")
                val = low|(v<<8)
                lo,hi = latest[reg],latest[reg+1]
                need(lo[0]<i and hi[0]<i and lo[3] in (gen-1,gen) and hi[3] in (gen-1,gen), "RF half byte origin epoch")
                category = ''.join('C' if o[3]==gen else 'P' for o in (lo,hi))
                need(val==NOMINAL[reg], "RF numeric tear not in evidence")
                r={
                    "pass":gen, "record_low":i, "record_high":idx, "tick":t, "step":step,
                    "pc":h4(pc), "reg":h4(reg), "raw_word":h4(val),
                    "low_record":lo[0], "high_record":hi[0], "low_tick":lo[1], "high_tick":hi[1],
                    "low_pc":h4(lo[2]), "high_pc":h4(hi[2]), "low_pass":lo[3], "high_pass":hi[3],
                    "class_cp_low_high":category, "group_byte_stores_pending":8-pos,
                    "observed_irq_metadata":"UNATTRIBUTED"
                }
                group_reads.append(r)
                pending_pair = None
        if pos:
            rowset.append(dict(zip(
                ("pass","record","tick","step","pc","logical","resolved","width","kind","old_raw","value_raw"),
                (gen,idx,t,step,h4(pc),h4(logical),h4(a),width,'W' if w else 'R',h2(old),h2(v)))))
            if pos==8:
                need(not pending_pair, "RF interrupted two-byte observation")
                if group_reads:
                    need(not num_changes, "RF coverage is stable raw, not numeric tear")
                    reads.extend(group_reads)
                    source_rows.extend(rowset)
                groups.append(dict(zip(
                    ("pass","first_record","last_record","first_tick","last_tick","duration_model_ticks",
                     "numeric_bytes_changed","internal_word_reads","mixed_word_provenance_reads"),
                    (gen,first[0],idx,first[1],t,t-first[1],num_changes,len(group_reads),
                     sum(r["class_cp_low_high"] in ("PC","CP") for r in group_reads)))))
                pos, rowset = 0,[]
    need(pos==0 and {a:end[a-0x18] for a in RF}==saved, "RF terminal snapshot")
    return groups, reads, source_rows

def vs_table(actual, expected, label):
    need(expected==[{k:str(v) for k,v in x.items()} for x in actual], label)

def verify_cold(z, override=None):
    x={int(r["step"]):r for r in csv_rows(z.read("docs_ledger/v32/b25.csv"))}
    m=dict(x[95]) if override is None else override
    def select(row): return tuple(row[k] for k in ("pc","next","ptr","r68","r6a","r6c","r6e"))
    end=x[107]
    need(select(m)==("2f62","2f67","fde5","0","0","0","0"), "COLD marker is not group completion")
    need(select(end)==("2f95","2f99","fde5","ea00","eafe","ebfa","f8ce"), "COLD last store")
    return {"capture":"v32 independent cold", "marker":m, "all_four_loaded":end}

def verify_same_run_4400(diag, shutdown, path, mask):
    need(prefix(mask,0x2000,0x2D5A,"b21f1dc6") and prefix(mask,0x2000,0x3C75,"8a1d24d753") and
         prefix(mask,0x2000,0x3C7A,"c21e24"),"EXACT diagnostic and backup PC bytes")
    d=diag.read("agent_online38/run/b25/native_read.csv")
    r={int(x["address"],16): (lin,int(x["cycle"]),int(x["value"],16))
       for lin,x in enumerate(csv_rows(d,";"),2) if x["address"] in ("4400","4401")}
    want={0x4400:(3080,147156682,0xE5),0x4401:(3083,147156766,0xFD)}
    need(r==want,"DIAG targeted read source or run mismatch")
    out={}
    with path.open("rb") as fp:
        with mmap.mmap(fp.fileno(),0,access=mmap.ACCESS_READ) as mm:
            need(len(mm)==113222839 and sha(mm)==WR,"DIAG pinned local write source")
            # Only two claimed same-run last-write targets, not a rerun of the SRAM phase footprint suite.
            for seq,t,pc,a,val in RAW_WRITE.iter_unpack(mm):
                if a in r:
                    need(t!=r[a][1], "DIAG ambiguous order")
                    if t<r[a][1]:
                        out[a]=(seq,t,pc,val)
    need(out=={0x4400:(856593,147021404,0x2F62,0xE5),
               0x4401:(856594,147021404,0x2F62,0xFD)}, "DIAG last write provenance")
    s=shutdown.read("agent_p24_shutdown/valid_b25.log").decode("ascii").splitlines()
    fields=[s[i-1].split(";") for i in range(43042,43046)]
    need(fields==[["RAM","12292802","3c75","R","4000","cc"],
                  ["RAM","12292802","3c75","R","4001","cc"],
                  ["RAM","12292824","3c7a","W","4400","cc"],
                  ["RAM","12292824","3c7a","W","4401","cc"]],"SHUTDOWN separate firmware copy, not physical alias")
    return {"archived_diagnostic_read":[r[a] for a in sorted(r)],
            "diagnostic_last_writer":[out[a] for a in sorted(r)],
            "shutdown_independent_capture":fields, "diagnostic_and_shutdown_clock_join":False}

def rejected(name, fn, prefix0):
    try:
        fn()
    except ValueError as e:
        need(str(e).startswith(prefix0), "NEGATIVE unrelated rejection "+name+": "+str(e))
        return {"case":name,"result":str(e)}
    raise ValueError("NEGATIVE false acceptance "+name)

def main():
    a=argparse.ArgumentParser(description=__doc__)
    a.add_argument("workspace",type=Path)
    p=a.parse_args().workspace
    root=p/"m6_sram_ownership_r1"
    with open_pinned(root,RELEASE) as z, open_pinned(root,CPU) as cpu, open_pinned(p,BOOT) as boot, \
         open_pinned(root,STOP) as stop, open_pinned(p,DIAG) as diag:
        release_members=manifest(z,"SHA256SUMS")
        rom=stop.read("stock25/b25/7951.bin")
        mask=stop.read("temp_audit/mask.bin")
        validate_profile(rom,mask)
        raw=cpu.read("boot/watch/ram_access.bin")
        start=cpu.read("boot/watch/ram_start.bin")
        end=cpu.read("boot/watch/ram_end.bin")
        pins=json.loads(cpu.read("input_pins.json")); hist=json.loads(cpu.read("boot_run.log"))
        watch=cpu.read("boot/watch/summary.txt").decode("ascii").strip()
        boundaries=csv_rows(cpu.read("boot/watch/ram_window.csv"),";")
        need((pins["B25"],pins["mask"],pins["scenario"],sha(cpu.read("boot/scenario.csv")),hist["watch_sha256"],sha(raw))==
             (ROM,MASK,SCE,SCE,TRACE,TRACE),"CPU53 detached source profile and observer pins")
        need(watch==hist["watch"]==hist["off"] and re.fullmatch(
             r"status=complete steps=2665556 model_cycles=36000004 events=17503/17503 resets=0 watchdog=0 "
             r"HSI_lost=0 HSO_overwrite=0 overruns=0 collisions=0 ROM_check=PASS final_4472_raw=8000 "
             r"final_CD_raw=50 board_frames=446 mask=stock_B25 offline_no_uart_client=1", watch) is not None,
             "CPU53 archived completion")
        a1,a2=boundaries
        need((a1["tick"],a2["tick"],a2["step"],a1["records"],int(a2["records"]),len(raw)//REC.size)==
             ("0","36000004","2665556","0",108882,108882),"CPU53 historic capture limits")
        groups,reads,src=verify_successor_records(raw,start,end)
        gtable=csv_rows(z.read("observations/group_refreshes.csv"))
        rtable=csv_rows(z.read("observations/in_flight_word_reads.csv"))
        stable=csv_rows(z.read("observations/in_flight_source_rows.csv"))
        vs_table(groups,gtable,"GROUP source projection")
        vs_table(reads,rtable,"WORD source projection")
        vs_table(src,stable,"BYTE in-flight exact source")
        aggregates=(len(groups),len(reads),len({r["pass"] for r in reads}),
                    Counter(r["class_cp_low_high"] for r in reads),Counter(r["reg"] for r in reads))
        need(aggregates==(384,30,12,{"CC":21,"PP":4,"PC":5},{"0068":15,"006A":3,"006C":12}), "EXACT independent counts")
        mixed=[r for r in reads if r["class_cp_low_high"]=="PC"]
        need([(r["pass"],r["pc"],r["reg"],r["raw_word"]) for r in mixed]==
             [(138,"DAC4","006C","EBFA"),(174,"DAC4","006C","EBFA"),(182,"DAC4","006C","EBFA"),
              (286,"E3BB","006A","EAFE"),(295,"DAC4","006C","EBFA")],"MIXED exact distinct sources")
        cold=verify_cold(boot)
        role=verify_same_run_4400(diag,stop,p/"agent_online38/run/b25/qualified_writes.bin",mask)
        own=csv_rows(z.read("observations/b25_phase_ownership.csv"))
        need(len(own)==8192 and all(r["qualified_free"]=="False" for r in own),"No source row declares proven free")
        fake_role=[dict(r) for r in rtable]
        victim=next(v for v in fake_role if v["class_cp_low_high"]=="PC")
        victim["low_record"],victim["low_pass"],victim["class_cp_low_high"]="2345","138","CC" # raw EBFA unchanged
        high_idx=mixed[0]["high_record"]
        need(raw[REC.size*high_idx+22]==raw[REC.size*high_idx+23],"NEGATIVE deletes an identical-value store")
        reduced=raw[:REC.size*high_idx]+raw[REC.size*(high_idx+1):]
        neg=[
            rejected("RAW EBFA unchanged but exact prior store is relabeled same-generation",
                     lambda:vs_table(reads,fake_role,"WORD source projection"),"WORD source projection"),
            rejected("delete an unchanged EB high-byte write while nominal bytes remain identical",
                     lambda:verify_successor_records(reduced,start,end),"RF loader store sequence"),
            rejected("4400=FDE5 plus falsely copied final registers at cold step 95",
                     lambda:verify_cold(boot,{**cold["marker"],"r68":"ea00","r6a":"eafe","r6c":"ebfa","r6e":"f8ce"}),
                     "COLD marker"),
            rejected("B20 with equal pointer directory is not this exact B25",
                     lambda:validate_profile(stop.read("stock25/b20/7951.bin"),mask),"ORIGINAL PROFILE"),
        ]
        print(json.dumps({
            "scope":"ARCHIVE_REOPENED; stock B25 model only; no work on vehicles or new VM runs",
            "origins":"C=current pass, P=immediately previous pass; low byte then high",
            "release_sha256":RELEASE[1], "release_checksummed_members":release_members,
            "source_sha256":{"cpu53":CPU[1],"cold":BOOT[1],"diagnostic":DIAG[1],"shutdown":STOP[1],"watch_member":TRACE,
                             "input_tape":SCE,"B25":ROM,"mask":MASK},
            "cpu53_archived_summary":watch,"source_records":len(raw)//REC.size,
            "loader_passes":len(groups),"passes_with_in_flight_reads":aggregates[2],
            "word_reads":len(reads),"only_nominal_word_values_in_these_windows":True,"sources_both_halves":aggregates[3],
            "by_register":aggregates[4],"mixed_read_witnesses":mixed,"in_flight_max_model_ticks":max(g["duration_model_ticks"] for g in groups if g["internal_word_reads"]),
            "maximum_any_refresh_group_model_ticks":max(g["duration_model_ticks"] for g in groups),
            "equal_value_observed_not_proven_numeric_tear":True,
            "capture_irq_attribution":"UNKNOWN (raw observer tag 255 is not evidence of no ISR)",
            "cold_4400":cold,"4400_role_depends_on_independent_capture":role,
            "phase_ownership_labels_are_not_qualification":True,
            "held_no_writable_address":True,"negatives":neg
        },ensure_ascii=False,indent=2,sort_keys=True))
if __name__=="__main__": main()
