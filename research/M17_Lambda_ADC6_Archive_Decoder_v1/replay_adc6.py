"""Independently join exact existing tester/ECU/ADC observer bytes from fixed DOT47 B25 archives."""
import argparse
from bisect import bisect_left, bisect_right
import csv
import io
import json
from pathlib import Path
import re
import struct
import zipfile
from decode_adc6 import CHECKPOINT_SHA, IDENT, PROFILE, Origin, Profile, decode_pair, require, Reject
from project_sources import BYTE_RANGES, CASES, DOT47_SHA, MASK_SHA, PRG_SHA, ROM_SHA, ROLES, canon, sha

CHECKPOINT_NAME = "Motronic_405_M17_Archived_ADC6_Raw_Projection.zip"
CHECKPOINT_BYTES = 233050
SCHEMA = "motronic405-diag-value-witness.v1"
EXPECTED_RAW = dict(zip(CASES, (400, 777, 800)))

def safe_json(data):
    def closed(pairs):
        out = {}
        for k, v in pairs:
            require(k not in out, "DUPLICATE_JSON")
            out[k] = v
        return out
    return json.loads(data, object_pairs_hook=closed)

def read_checkpoint(raw):
    require(type(raw) is bytes and len(raw) == CHECKPOINT_BYTES and sha(raw) == CHECKPOINT_SHA,
            "TRUSTED_PROJECTION_SHA")
    expected = {"SOURCE_PROJECTION.json", "native_byte_slices.json", "coord47/inputs.sha256"}
    expected.update(f"coord47/{c}/{r}" for c in CASES for r in ROLES)
    with zipfile.ZipFile(io.BytesIO(raw)) as z:
        infos = z.infolist()
        require(len(infos) == len(expected) and {f.filename for f in infos} == expected and
                all(0 < f.file_size <= 300_000 for f in infos) and z.testzip() is None,
                "PROJECTION_ZIP_MEMBERS")
        files = {f.filename: z.read(f) for f in infos}
    manifest = safe_json(files["SOURCE_PROJECTION.json"])
    require(manifest["schema"] == "motronic405-m17-archive-projection.v1" and
            manifest["kind"] == "ARCHIVED_STOCK_VM_TRACE_PROJECTION" and
            manifest["parent_archive_sha256"] == DOT47_SHA and
            manifest["cases"] == list(CASES) and manifest["fresh_vm_runs"] == 0 and
            manifest["physical_sessions"] == 0, "PROJECTION_MANIFEST")
    roles = manifest["members"]
    require(set(roles) == expected - {"SOURCE_PROJECTION.json"}, "PROJECTION_MEMBER_AUTHORITY")
    for key, meta in roles.items():
        val = files[key]
        require(len(val) == meta["length"] and sha(val) == meta["sha256"], "PROJECTION_MEMBER_SHA")
        if key.startswith("coord47"):
            require(meta["parent_member"] == key, "PROJECTION_MEMBER_RENAMED")
    return files, manifest

def num(s, base=10):
    require(type(s) is str and re.fullmatch(r"-?[0-9]+" if base == 10 else r"[0-9a-f]+", s) is not None,
            "NUMERIC_OBSERVER_FIELD")
    return int(s, base)

def records(blob, header):
    out = []
    r = csv.reader(io.StringIO(blob.decode("ascii")), delimiter=";")
    keys = tuple(next(r))
    require(keys == tuple(header.split(";")), "CSV_HEADER")
    for row in r:
        require(r.line_num == len(out) + 2 and len(row) == len(keys), "CSV_ROW")
        out.append((r.line_num, dict(zip(keys, row))))
    return out

def verify_primary(files):
    bundle = safe_json(files["native_byte_slices.json"])
    require(bundle["schema"] == "motronic405-m17-raw-byte-slices.v1" and bundle["sources"] == {
        "rom": {"length": 32768, "sha256": ROM_SHA},
        "mask": {"length": 8192, "sha256": MASK_SHA},
        "prg": {"length": 118169, "sha256": PRG_SHA}}, "SOURCE_IDENTITY")
    require(set(bundle["slices"]) == {x[1] for x in BYTE_RANGES}, "SOURCE_SLICE_SET")
    windows = {}
    for kind, name, address, count in BYTE_RANGES:
        val = bundle["slices"][name]
        a = bytes.fromhex(val["raw_hex"])
        decoded = bytes(x ^ 0xF7 for x in a) if kind == "prg" else a
        base = {"rom": 0x8000, "mask": 0x2000, "prg": 0}[kind]
        require(val["source"] == kind and val["address_hex"] == f"{address:04x}" and
                val["file_offset"] == address - base and val["length"] == count and
                len(a) == count and decoded.hex() == val["decoded_hex"], "SOURCE_SLICE_BINDING")
        windows[name] = (address, decoded)
    def at(name, address, hx):
        root, data = windows[name]
        exp = bytes.fromhex(hx)
        p = address - root
        require(p >= 0 and data[p:p + len(exp)] == exp, "SOURCE_OPCODE_" + f"{address:04X}")
    (_, job) = windows["job_table_entry"]
    require(job[:64].rstrip(b"\0") == b"STATUS_L_SONDE" and struct.unpack_from("<I", job, 64)[0] == 0x62D5,
            "PRG_JOB")
    _, td = windows["table_descriptor"]
    require(td[:64].rstrip(b"\0") == b"BETRIEBSWMATRIX" and struct.unpack_from("<4I", td, 64) == (
        0x9F28, 0, 8, 10), "PRG_MATRIX_DESCRIPTOR")
    _, h = windows["matrix_header"]
    _, r = windows["matrix_row_L_Sonde"]
    require(h == b"NAME\0QUELLE\0ZELLE\0ORD\0TYP\0FAKT_A\0FAKT_B\0EINH\0" and
            tuple(r.decode("ascii").split("\0")) == ("L_Sonde", "ADC", "0x06", "HL", "1", "0.00125", "0", "V", ""),
            "PRG_SCALE")
    at("job_entry", 0x62D8, "00181d08004c5f536f6e6465")
    at("adc_source_branch", 0x637B, "20181d040041444300107070000000")
    at("adc_request_and_reply_kind", 0x6400, "00181d040004000800")
    at("adc_request_and_reply_kind", 0x6409, "7d181e06005a454c4c45006731101e01101e")
    at("adc_request_and_reply_kind", 0x641B, "00921d0300002a111e1d")
    at("adc_request_and_reply_kind", 0x6425, "02951e0200fb")
    at("adc_request_and_reply_kind", 0x6431, "02951e0200fd")
    at("adc_request_and_reply_kind", 0x643D, "02951e0200fe")
    at("ord_HL_word", 0x6496, "20181d0300484c00")
    at("ord_HL_word", 0x64A4, "0029001e04000029011e0300")
    at("type1_affine_check", 0x64C3, "20181d02003100107013000000")
    at("affine_conversion", 0x64E3, "681325107d181d070046414b545f41003a11241d3d112524")
    at("affine_conversion", 0x64FB, "7d181d070046414b545f42003a11241d3b112524")
    at("result_value", 0x6583, "388114005354415455535f4c5f534f4e44455f574552540024")
    at("result_unit", 0x65AC, "398114005354415455535f4c5f534f4e44455f45494e48001d")

    at("adc_entry", 0x2B51, "b30177461cb01c1d990e1cd10c")
    at("direct_mux_split", 0x2B6D, "99061cd111")
    at("adc_and_reply", 0x2B83, "55081d02fdfd3b02fdb00321b00220")
    at("adc_and_reply", 0x2B92, "b0201e71071e981d1ed7cd887022d7c8")
    at("adc_and_reply", 0x2BA2, "080620c701974621c701984620b1051c")
    at("adc_and_reply", 0x2BB7, "b30180801c")
    at("serial_tx", 0x23E8, "b27b07")
    at("ordinary_scanner_first_slot", 0x8196, "0e004046")
    at("ordinary_scanner_prior_result", 0xDABB, "ac0346")
    at("ordinary_scanner_word_pointer_and_store", 0xDAE4, "c64403")
    return {"formula": "V_display = RAW10 / 800", "primary_result": "DIOLUM reconstructed from BMW DIS; no OEM PRG claimed",
            "prg_entry": "62D5", "prg_matrix_row": "A063", "prg_xsend": "6421",
            "hl_bytes": {"high_at_reply_offset": 3, "low_at_reply_offset": 4},
            "accepted_reply": "FB only", "prg_template_types": ["FB","FD","FE"],
            "rom_scanner": {"pc": "DAE4", "address": "4640", "format": "separate normalized RAW8 channel; not frame data"},
            "mask": {"adc_entry_pc": "2B51", "command_write_pc": "2B83", "adc_command_hex": "0e",
                     "tag_check_pc": "2B95/2B98", "u10_shift_pc": "2BA2",
                     "reply_buffer_stores": ["2BA5 -> 4697 high", "2BAA -> 4698 low"],
                     "type_lookup": "2BB7 -> 8080", "observed_uart_write_pc": "23E8"},
            "oem_support": {"page": "BMW ETM 1210.7-e, 11/92, p158", "unit": "voltage",
                            "oxygen_signal": "DME pin 70", "oxygen_return": "DME pin 71",
                            "url": "https://shark.armchair.mb.ca/~dave/BMW/e34/e34_92.pdf#page=158",
                            "physical_transfer_measured": False}}

def replay_case(files, case):
    root = f"coord47/{case}/"
    def read(name, head):
        return records(files[root+name+".csv"], head)
    def event(t, q, b, line, row):
        return (t, q, b, line, row)
    wire = read("wire", "start;bit;cut;sample_stop;idle_after_cut;decoded;sent;wire_result")
    cl = read("client", "event;cycle;data;bit9;stop")
    snap = read("snapshot_read", "response_cycle;command;param;seq;data_hex")
    ser = read("serial", "cycle;pc;addr;value;con_before;baud_before;busy_before;deadline")
    act = read("adc_native", "cycle;pc;address;value")
    conv = read("adc_conversions", "cycle;pc;command;selector;raw10")
    scan = read("scanner_publish", "cycle;address;raw8")
    coverage = read("coverage", "pc_hex;executions")
    err = files[root+"summary.txt"].decode("ascii")
    require(err.splitlines()[0].startswith("status=client_done ") and
            all(re.search(rf"\b{k}=0\b", err) is not None
                for k in ("wd","overruns","collisions","HSO_overwrite","HSI_lost","software_resets")) and
            "ROM_check=PASS" in err, "CAPTURE_TERMINAL")

    events, tx_count = [], 0
    require(len(cl) % 3 == 0, "CLIENT_TRIPLE")
    for i in range(0, len(cl), 3):
        (line,t),(rx_line,rx),(st_line,stop)=cl[i:i+3]
        first, second, third = [num(x["cycle"]) for x in (t,rx,stop)]
        require((t["event"],rx["event"],stop["event"]) == ("TX","RX","STOP")
                and t["data"] == rx["data"] and t["bit9"] == rx["bit9"] == "0"
                and t["stop"] == "1" and stop["data"] == "0" and stop["bit9"] == "1"
                and first < second < third,
                "CLIENT_CONFIRMED_DELIVERY")
        a = num(t["data"],16)
        require(0 <= a <= 255, "CLIENT_BYTE")
        events.append(event(first,"TESTER",a,line,{"rx_cycle": second, "rx_line": rx_line,
                                                    "stop_cycle": third,"stop_line": st_line}))
        tx_count += 1
    last_start = -1
    for line,row in wire:
        tick, b = num(row["start"]), num(row["decoded"])
        require(last_start < tick < num(row["sample_stop"]) and
                row["wire_result"] == "OK" and
                b == num(row["sent"]) and 0 <= b <= 255, "ECU_WIRE_OBSERVED")
        events.append(event(tick,"ECU",b,line,row))
        last_start = tick
    events.sort()
    require(all(a[0] < b[0] for a,b in zip(events,events[1:])), "TRAFFIC_ORDER")
    cursor, complements = 0, 0
    def take(side, v=None):
        nonlocal cursor
        require(cursor < len(events), "TRAFFIC_SHORT")
        item=events[cursor]
        cursor += 1
        require(item[1] == side and (v is None or item[2] == v), "TRAFFIC_DIRECTION_OR_BYTE")
        return item
    def complement(side, known):
        nonlocal complements
        res=take(side, known ^ 0xFF)
        complements+=1
        return res
    def capture_block(side):
        first=take(side)
        count=first[2]
        require(3 <= count <= 31, "BLOCK_LEN")
        opposing="TESTER" if side=="ECU" else "ECU"
        out=[first]
        complement(opposing,count)
        for _ in range(count-1):
            res=take(side)
            out.append(res)
            complement(opposing,res[2])
        out.append(take(side,3))
        return bytes(x[2] for x in out),out

    for val in (0x55,0,0x81):
        take("ECU", val)
    complement("TESTER",0x81)
    ident, id_rows=capture_block("ECU")
    require(ident == IDENT, "ARCHIVE_IDENTIFICATION")
    origin=Origin(CHECKPOINT_SHA,case,1)
    profile=Profile(PROFILE,ROM_SHA,MASK_SHA,PRG_SHA,ident,origin)
    seqs=tuple(2+2*i for i in range(17))
    selects=(*range(16),255)
    require(len(snap) == len(seqs), "SNAPSHOT_COUNT")
    cs = [(num(x["cycle"]),line,x) for line,x in conv if x["pc"]=="2b83"]
    cs_ticks = [x[0] for x in cs]
    sources = {(num(x["cycle"]), num(x["addr"],16)): (line,x) for line,x in ser}
    require(len(sources) == len(ser), "SERIAL_NATIVE_DUPLICATE")
    pub = [(num(x["cycle"]),line,x) for line,x in scan if x["address"]=="4640"]
    pubs = [x[0] for x in pub]
    seen_pc = {nums["pc_hex"]:num(nums["executions"]) for _,nums in coverage}
    require(all(seen_pc.get(x,0) > 0 for x in ("2b51","2b83","2b8c","2b9b","2ba2","2ba5","2baa","2bb7","23e8","dabe","dae4")),
            "NATIVE_PC_COVERAGE")
    target, decoy = None, None
    for seq, sel, (snap_line, row) in zip(seqs, selects, snap):
        req, reqrows=capture_block("TESTER")
        rep, reprows=capture_block("ECU")
        require(req == bytes((4,seq,8,sel,3)) and rep[:3] == bytes((5,seq+1,0xFB)) and len(rep)==6,
                "DOT47_FIXED_PROFILE")
        est_end, wire_end = num(row["response_cycle"]), num(reprows[-1][4]["sample_stop"])
        next_start=events[cursor][0] if cursor<len(events) else float("inf")
        require(wire_end <= est_end < next_start and num(row["command"],16)==8 and num(row["param"],16)==sel
                and num(row["seq"],16)==seq+1 and bytes(num(v,16) for v in row["data_hex"].split())==rep[3:5],
                "SNAPSHOT_REPLY_MISMATCH")
        if sel not in (0,6):
            continue
        lo=num(str(reqrows[-1][4]["stop_cycle"]))
        hi=reprows[0][0]
        launches=cs[bisect_right(cs_ticks,lo):bisect_left(cs_ticks,hi)]
        witness=[(j,x) for j,x in act if lo < num(x["cycle"]) < hi]
        require(len(launches)==len(witness) and len(witness)>0, "NATIVE_LAUNCH_WITNESS")
        for (tick,ln,x),(j,y) in zip(launches,witness):
            require(x["command"]==y["value"]==f"{sel+8:x}" and tick==num(y["cycle"]) and
                    x["pc"]==y["pc"]=="2b83" and num(y["address"],16)==2, "NATIVE_LAUNCH_SELECTOR")
        tick, conversion_line, v = launches[-1]
        raw10=num(v["raw10"])
        require(raw10==int.from_bytes(rep[3:5],"big"), "NATIVE_ADC_RESPONSE_JOIN")
        native_serial=[]
        for clock,side,byte,line,w in reprows:
            serial_line, s = sources.get((clock,7),(None,None))
            require(s is not None and s["pc"]=="23e8" and num(s["value"],16)==byte, "NATIVE_SERIAL_JOIN")
            native_serial.append(serial_line)
        op={"request_tx_lines":[x[3] for x in reqrows], "request_delivered_selector_rx_line":reqrows[3][4]["rx_line"],
            "target_command_pc":"2B83", "model_adc_start_cycle":tick,"adc_native_log_line":witness[-1][0],
            "adc_conversion_log_line":conversion_line,"adc_sfr":"0002", "adc_command_hex":v["command"],
            "core_observer_mux_sel_column":num(v["selector"]), "actual_chip_channel_from_ad_command":(num(v["command"],16)&7),
            "native_serial_pc":"23E8", "native_serial_tx_lines":native_serial,
            "modeled_wire_rx_lines":[x[3] for x in reprows],
            "snapshot_line":snap_line,"response_cycle":est_end,
            "capture_model_clock_unit":"DOT47_MODEL_CYCLES_NO_WALL_TIME",
            "request_hex":req.hex(),"reply_hex":rep.hex()}
        if sel==0:
            decoy={"raw10":raw10,**op}
            continue
        r=bisect_left(pubs,tick)-1
        require(r>=0, "SCANNER_PUBLICATION_MISSING")
        scan_tick,scan_line,s=pub[r]
        k=bisect_left([num(x["cycle"]) for _,x in conv],scan_tick)-1
        require(k>=0, "SCANNER_PRIOR_START_MISSING")
        scanner_src_line,scan_src=conv[k]
        require(scan_src["pc"]=="dabe" and scan_src["command"]=="e" and
                (num(scan_src["raw10"])>>2)==num(s["raw8"]) == raw10>>2, "SCANNER_SEPARATE_SOURCE_MISMATCH")
        decoded=decode_pair(profile,req,rep,request_origin=origin,reply_origin=origin)
        op["independent_scanner_decoy"]={"pc":"DAE4","address":"4640","line":scan_line,"cycle":scan_tick,
                                       "conversion_pc":"DABE","conversion_line":scanner_src_line,
                                       "raw8":num(s["raw8"]),"inverse_RAW10_bucket":[(raw10>>2)<<2,((raw10>>2)<<2)+3]}
        op["launch_count_in_exchange"]=len(launches)
        target=decoded | {"native_and_wire_join":op}
    require(cursor==len(events) and len(id_rows)==14 and len(wire)==187 and tx_count==184 and complements==167,
            "TRAFFIC_TERMINAL_COUNT")
    require(target is not None and decoy is not None and target["raw10"]==EXPECTED_RAW[case] and
            decoy["raw10"]==(400 if case=="a0_400_b25" else 111), "SELECTED_CASE_RAW")
    return target,decoy,{"ECU_bytes":len(wire),"tester_TX_and_RX_byte_pairs":tx_count,
                         "read_exchange_frames":len(snap),"inverted_ack_pairs_verified":complements}

def verify_semantics(files, manifest):
    primary=verify_primary(files)
    p=files["coord47/inputs.sha256"].decode("ascii")
    require(f"{ROM_SHA}  stock25/b25/7951.bin" in p and f"{MASK_SHA}  temp_audit/mask.bin" in p,
            "ORIGINAL_WORKER_PROFILE_PINS")
    samples, unrelated, summary=[],{}, {}
    for case in CASES:
        item,decoy,stats=replay_case(files,case)
        exact_origin=manifest["original_stimulus_refs"][case]["initial_relevant_rows"]
        require({x["row"] for x in exact_origin}=={f'0;ADC;0;{decoy["raw10"]}',f'0;ADC;6;{item["raw10"]}'},
                "STIMULUS_ORIGIN")
        samples.append(item)
        unrelated[case]=decoy
        summary[case]=stats
    require(samples[0]["payload_hex"]==unrelated["a0_400_b25"]["reply_hex"][6:10]=="0190" and
            unrelated["a0_400_b25"]["request_hex"][6:8]=="00" and
            samples[0]["source"]["request_hex"][6:8]=="06", "EQUAL_RAW_NEGATIVE_ANCHOR")
    return {"schema":SCHEMA,"scope":"HOST_ONLY_STOCK_ARCHIVE",
            "fresh_VM_runs":0,"physical_sessions":0,"transport_enabled":False,"write_enabled":False,
            "DOT47_source_SHA256":DOT47_SHA,"raw_projection_SHA256":CHECKPOINT_SHA,
            "native_readonly_samples":samples,"ADC0_equal_payload_decoy":unrelated["a0_400_b25"],
            "archive_traffic_accounting":summary,"primary_evidence":primary}

def replay(raw):
    return verify_semantics(*read_checkpoint(raw))

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("archive",type=Path)
    args=p.parse_args()
    try:
        with args.archive.open("rb") as f:
            report=replay(f.read(CHECKPOINT_BYTES+1))
    except Reject as e:
        p.exit(2,f"REFUSED: {e}\n")
    # Never stream unverified partial observations.
    print(canon(report).decode("ascii"),end="")

if __name__=="__main__":
    main()
