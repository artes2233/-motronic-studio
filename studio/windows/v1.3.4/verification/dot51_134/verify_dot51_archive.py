"""Independently join stored DOT51 bytes, native operand rows and UI fixture."""
import csv, hashlib, json, sys
from pathlib import Path

def records(path):
    with path.open(encoding="utf-8-sig",newline="") as f:
        return list(csv.DictReader(f,delimiter=";"))

def verify(asset, native_reads, rt):
    fixture=json.loads((asset/"Motronic405_DOT51_DTC29_UI_fixture.json").read_text())
    rom=hashlib.sha256((rt/"7951.bin").read_bytes()).hexdigest()
    mask=hashlib.sha256((rt/"mask.bin").read_bytes()).hexdigest()
    assert rom=="57302f5be00760fae50a1a4e033a19ba7206b0709201f44d5e21f086f4536822"
    assert mask=="5923ed1baf97bf52dcd9b01f62e9414239412af846ad310ae63c539a473e61b8"
    assert fixture["bytes_per_dtc"]==5 and fixture["full_b25_data_records"]==20
    assert fixture["continuation_ack_only_frames"]==10 and fixture["empty_list_behavior"]=="not established"
    assert fixture["physical_data"] is False and fixture["cleaner_or_writer"] is False
    labels=("2b10","2b16","2b1c","2b22","2b28")
    reads=[r for r in records(native_reads) if r["pc"] in labels]
    assert len(reads)==100
    for i in range(0,len(reads),5):
        rr=reads[i:i+5]
        assert tuple(x["pc"] for x in rr)==labels
        assert all(r["index"]==rr[0]["index"] and r["list_hex"]==rr[0]["list_hex"] for r in rr)
        assert [int(r["ptr"],16) for r in rr]==list(range(int(rr[0]["ptr"],16),int(rr[0]["ptr"],16)+5))
    snap=records(asset/"snapshot_read.csv");wire=records(asset/"wire.csv")
    assert len(snap)==30 and len(wire)==327
    def payload(q):
        assert all(v["wire_result"]=="OK" and v["decoded"]==v["sent"] for v in q)
        return bytes(int(v["decoded"]) for v in q)
    assert payload(wire[:3])==bytes([0x55,0,0x81])
    assert payload(wire[3:17])==bytes([13,1,246])+b"5040021620"+bytes([3])
    pos=17;seen=[];gaps=[];ack=rec=0
    for i,z in enumerate(snap):
        k=i%6;group=i//6
        seq=int(z["seq"],16);assert seq==2*(i+1)+1
        q=9 if k<4 else 4
        pos+=3
        w=wire[pos:pos+q];frame=payload(w)
        assert frame[0]==len(frame)-1 and frame[1]==seq and frame[-1]==3
        tick=int(z["response_cycle"])
        gaps.append(tick-int(w[-1]["sample_stop"]))
        assert tick>int(w[-1]["sample_stop"])
        if k<4:
            assert frame[2]==0xfc
            rr=reads[5*rec:5*(rec+1)]
            expected=bytes(int(y["value"],16) for y in rr)
            assert tick>int(rr[-1]["cycle"])
            assert frame[3:8]==expected==bytes(int(t,16) for t in z["data_hex"].split())
            if expected[0]==0x29:
                u=fixture["observed_dtc_29"][group]
                assert u["ordinal"]==group+1 and u["archive_cycle"]==tick and u["payload_hex"]==expected.hex(" ",1).upper()
                assert u["active"]==bool(expected[1]&64) and u["latched"]==bool(expected[1]&128)
                assert (u["freeze_cd_raw"],u["freeze_cb_raw"],u["fifth_byte_raw"])==tuple(expected[2:])
                seen.append([tick,u["payload_hex"],pos+2,pos+q+1])
            rec+=1
        else:
            assert frame[2]==9 and z["data_hex"]==""
            ack+=1
        pos+=q
    assert pos==327 and len(seen)==5 and rec==20 and ack==10
    assert seen[3][1]==seen[4][1] and seen[3][0]!=seen[4][0] and seen[3][2]!=seen[4][2]
    assert min(gaps)==162 and max(gaps)==176
    return {"mode":"ARCHIVE_ONLY","status":"PASS_EXACT_ORIGINAL_DOT51_B25_WIRE_AND_CPU_READS",
      "rom_sha256":rom,"mask_sha256":mask,"complete_data_records":rec,"continuation_empty_payload_acks":ack,"raw_cpu_read_bytes_joined":len(reads),
      "native_wire_rows":pos,"observed_code_29":seen,"snapshot_tick_minus_wire_sample_model_ticks":[min(gaps),max(gaps)],
      "empty_list_confirmed":False,"hardware_contact":False,"for_current_diagnostic":False}

if __name__=="__main__":
    print(json.dumps(verify(*map(Path,sys.argv[1:])),ensure_ascii=False,indent=2,sort_keys=True))
