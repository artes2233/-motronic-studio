"""Host-only positive/negative checks; never spawns a VM, network client, or transport process."""
import argparse
from dataclasses import replace
import json
from pathlib import Path
from decode_adc6 import *
from project_sources import canon, zipped, sha
from replay_adc6 import CHECKPOINT_NAME, read_checkpoint, replay, verify_semantics

def main(path):
    raw=path.read_bytes()
    files,metadata=read_checkpoint(raw)
    report=replay(raw)
    samples=report["native_readonly_samples"]
    assert report==json.loads(Path(__file__).with_name("replay.json").read_bytes())
    expect=[
        ("a6_400_b25",400,"0.50000",26433790,26926792,6822,100),
        ("a0_400_b25",777,"0.97125",26434796,26918334,6822,194),
        ("a6_800_b25",800,"1.00000",26275426,26765144,6782,200),
    ]
    for (case,value,disp,t,out,line,raw8),item in zip(expect,samples,strict=True):
        j=item["native_and_wire_join"]
        assert item["source"]["case"]==case and item["raw10"]==value and item["display"]["decimal"]==disp
        assert j["model_adc_start_cycle"]==t and j["response_cycle"]==out and j["adc_conversion_log_line"]==line
        assert j["independent_scanner_decoy"]["raw8"]==raw8 and j["actual_chip_channel_from_ad_command"]==6
        assert j["core_observer_mux_sel_column"]==1 and j["launch_count_in_exchange"]==1
        assert j["request_hex"]=="040e080603" and j["modeled_wire_rx_lines"]==list(range(83,89))
        assert item["fresh"] is item["physical"] is item["write_enabled"] is False
        assert item["afr"] is item["lambda_ratio"] is item["physical_sensor_voltage"] is None
    assert report["fresh_VM_runs"]==report["physical_sessions"]==0
    assert sum(x["read_exchange_frames"] for x in report["archive_traffic_accounting"].values())==51
    assert sum(x["inverted_ack_pairs_verified"] for x in report["archive_traffic_accounting"].values())==501
    assert sum(x["ECU_bytes"] for x in report["archive_traffic_accounting"].values())==561
    assert sum(x["tester_TX_and_RX_byte_pairs"] for x in report["archive_traffic_accounting"].values())==552

    # Different implementation for exact rational numeric expectations across the whole syntactic domain.
    from decimal import Decimal
    origin=Origin(CHECKPOINT_SHA,"a6_400_b25",1)
    prof=Profile(PROFILE,ROM_SHA,MASK_SHA,PRG_SHA,IDENT,origin)
    req=bytes.fromhex("040e080603")
    rep=bytes.fromhex("050ffb019003")
    def decode(a=req,b=rep,profile=prof,rx=origin,tx=origin):
        return decode_pair(profile,a,b,request_origin=tx,reply_origin=rx)
    for k in range(1024):
        vv=rep[:3]+k.to_bytes(2,"big")+rep[5:]
        obs=decode(b=vv)
        assert obs["display"]["decimal"]==format(Decimal(k)*Decimal("0.00125"),".5f")
        assert obs["display"]["microvolts_display_only"]==k*1250
        assert ("ADC_RAIL_NO_PHYSICAL_VALIDITY" in obs["quality"])==(k in (0,1023))
    assert decode(b=rep[:3]+b"\x01\0\x03")["raw10"]==256
    assert decode(b=rep[:3]+b"\0\x01\x03")["raw10"]==1

    denials={}
    def refuse(name,expected,fn):
        try:
            fn()
        except Reject as e:
            assert str(e)==expected,(name,expected,str(e))
            denials[name]=str(e)
        else:
            raise RuntimeError("accepted negative "+name)
    other=replace(origin,case="a0_400_b25")
    stale=replace(origin,epoch=0)
    refuse("unsupported_family","PROFILE",lambda:decode(profile=replace(prof,key="dme31_r")))
    refuse("wrong_exact_stock_rom","ROM_SHA",lambda:decode(profile=replace(prof,rom_sha256="7eba438b820cc14dc31d2b2c44b36c021353f3b859ebb3239bb928cafa862f35")))
    refuse("different_mask","MASK_SHA",lambda:decode(profile=replace(prof,mask_sha256="0"*64)))
    refuse("actual_ratio_prg","PRG_SHA",lambda:decode(profile=replace(prof,prg_sha256="08b6250ef200081d8f3d75f04516f09d4939d10e5610ab055b06d372f8ff386c")))
    refuse("F6_id_fingerprint_changed","IDENTIFICATION",lambda:decode(profile=replace(prof,ident_block=IDENT[:-2]+b"1\3")))
    refuse("archive_not_sealed","CAPTURE_SCOPE",lambda:decode(profile=replace(prof,source=replace(origin,archive_sha256="0"*64))))
    refuse("wrong_profile_epoch_even_with_matching_wire","CAPTURE_SCOPE",lambda:decode(profile=replace(prof,source=stale),rx=stale,tx=stale))
    refuse("same_profile_other_capture_reply","CROSS_OR_STALE_EPOCH",lambda:decode(rx=other))
    refuse("stale_epoch_reply","CROSS_OR_STALE_EPOCH",lambda:decode(rx=stale))
    refuse("boolean_epoch_not_integer","CROSS_OR_STALE_EPOCH",lambda:decode(rx=replace(origin,epoch=True)))
    refuse("reply_without_request","REQUEST_SHAPE",lambda:decode(a=b""))
    refuse("request_wrong_type","REQUEST_SHAPE",lambda:decode(a="040e080603"))
    refuse("request_length_header","REQUEST_SHAPE",lambda:decode(a=b"\x05"+req[1:]))
    refuse("request_other_command","NOT_NAMED_ADC6_READ",lambda:decode(a=bytes.fromhex("040e010603")))
    d=report["ADC0_equal_payload_decoy"]
    assert d["reply_hex"][6:10]==rep.hex()[6:10]=="0190"
    refuse("actual_equal_value_other_selector","NOT_NAMED_ADC6_READ",
           lambda:decode(a=bytes.fromhex(d["request_hex"]),b=bytes.fromhex(d["reply_hex"])))
    refuse("reserved_or_wrap_request_sequence","REQUEST_SEQUENCE",lambda:decode(a=bytes.fromhex("0400080603")))
    refuse("request_odd_sequence","REQUEST_SEQUENCE",lambda:decode(a=bytes.fromhex("040f080603")))
    refuse("reply_length_header","REPLY_SHAPE",lambda:decode(b=b"\x04"+rep[1:]))
    refuse("trailing_or_concatenated_frame","REPLY_SHAPE",lambda:decode(b=rep+b"\0"))
    refuse("partial_or_wrong_terminator","REPLY_SHAPE",lambda:decode(b=rep[:-1]+b"\x04"))
    refuse("misrouted_FE","REPLY_KIND",lambda:decode(b=bytes.fromhex("050ffe00c203")))
    refuse("misrouted_FD","REPLY_KIND",lambda:decode(b=bytes.fromhex("050ffd019003")))
    refuse("wrong_reply_sequence","REPLY_SEQUENCE",lambda:decode(b=bytes.fromhex("050dfb019003")))
    refuse("raw_above_10_bits","ADC10_RANGE",lambda:decode(b=bytes.fromhex("050ffb040003")))
    refuse("reversed_real_400_payload","ADC10_RANGE",lambda:decode(b=bytes.fromhex("050ffb900103")))
    # Externally pinned truth is not the archive's own member manifest.
    manifest=metadata.copy(); manifest["members"]=metadata["members"].copy()
    forged=files.copy()
    key="coord47/a6_400_b25/adc_conversions.csv"
    needle=b"26433790;2b83;e;1;400"
    assert files[key].count(needle)==1
    forged[key]=files[key].replace(needle,b"26433790;2b83;e;1;401")
    manifest["members"][key] = manifest["members"][key] | {"sha256":sha(forged[key])}
    forged["SOURCE_PROJECTION.json"]=canon(manifest)
    refuse("modified_member_and_self_resealed_archive","TRUSTED_PROJECTION_SHA",lambda:replay(zipped(forged)))
    # Validate the semantics too, not only the fingerprint.
    refuse("independent_native_value_disagrees","NATIVE_ADC_RESPONSE_JOIN",lambda:verify_semantics(forged,manifest))
    def perturb(path,old,new):
        assert files[path].count(old)==1,(path,old)
        tryfiles=files.copy()
        tryfiles[path]=files[path].replace(old,new)
        return verify_semantics(tryfiles,metadata)
    refuse("same_raw_wrong_sfr_command","NATIVE_LAUNCH_SELECTOR",
           lambda:perturb(key,needle,b"26433790;2b83;8;1;400"))
    refuse("same_byte_wrong_serial_pc","NATIVE_SERIAL_JOIN",
           lambda:perturb("coord47/a6_400_b25/serial.csv",b"26839122;23e8;7;90;",b"26839122;2b83;7;90;"))
    refuse("changed_received_selector_disagrees_with_complement","TRAFFIC_DIRECTION_OR_BYTE",
           lambda:perturb("coord47/a6_400_b25/client.csv",
                          b"TX;26123368;6;0;1\nRX;26126408;6;0;0",
                          b"TX;26123368;0;0;1\nRX;26126408;0;0;0"))
    refuse("snapshot_has_valid_different_payload","SNAPSHOT_REPLY_MISMATCH",
           lambda:perturb("coord47/a6_400_b25/snapshot_read.csv",b"26926792;8;6;f;1 90 ",b"26926792;8;6;f;1 91 "))
    refuse("response_cannot_be_replayed_as_request","REQUEST_SHAPE",lambda:decode(a=rep,b=rep))
    print(canon({"status":"PASS","positive_native_archived_samples":3,"all_raw10_formula_checks":1024,
                 "negative_cases":len(denials),"negative_vectors":denials,
                 "b25_different_live_runs":0,"physical_sessions":0,
                 "replay_report_sha256":sha(canon(report))}).decode("ascii"),end="")
if __name__=="__main__":
    p=argparse.ArgumentParser()
    p.add_argument("archive",nargs="?",type=Path,default=Path(__file__).with_name(CHECKPOINT_NAME))
    main(p.parse_args().archive)
