"""Read-only source/record census for the unchanged stock worker's bench-v1 inputs."""
import argparse
from collections import Counter
from pathlib import Path
from zipfile import ZipFile
import fresh_bridge as F
import adc2_profile as P

OLD_SHA="f77990238a916d6f3eae2bc22be5c5f8bf3c2a4279d90c07ac453602792734aa"
OLD_RECEIPT="c5263ced54e2a1d122f57d8919da04dffc632f912dae3f58b7714154aab98cf8"
SPEED="observed/speed.csv"
STATIC_SCOPE=(
    "Dedicated ADC0 command and DABB high read; archived downstream 457C/R8C not an arbitrary causal join.",
    "Input slot exists; no sample/read observed here. Not proof it can never execute.",
    "Direct scanner command 0A, result sink 463F. New single ABA proof separate from this archive.",
    "Direct scanner command 0B, sink 463E from static scanner route.",
    "Alternate command 0C issued at DB12 and completed high-byte read at DB42; no sink qualified here.",
    "Direct scanner command 0D, sink 4624 from static scanner route; worker does not snapshot 4624.",
    "Direct scanner command 0E, sink 4640 from static scanner route. Separate v27 correction experiments do not qualify this control here.",
    "Scanner 0F; template sinks 463C/463D/4644. One direct per-channel code in this worker, external MUX explicitly disabled; aux a recorded selector, not a separate applied input."
)

def audit(capture,receipt_path,observer_source,rom):
    expected=F.parse(F.block(receipt_path,16384,OLD_RECEIPT))
    F.need(expected["export_sha256"]==OLD_SHA,"EXACT_PREVIOUS_CAPABILITY_REFERENCE_REQUIRED")
    files,m=F.read_bundle(capture,expected)
    proof=P.original_route(rom)
    src=F.block(observer_source,8*1024*1024,F.SOURCE_SHA)
    from io import BytesIO
    with ZipFile(BytesIO(src)) as z:
        source={n:F.sha(z.read(n)) for n in ("src/bench_bounded.cpp","src/core58.inc","src/board.inc","src/bounded.inc")}
    cfg=F.parse(files["scenario.json"])
    F.need(cfg["rpm_nominal"]==2000 and cfg["phase_enabled"] is True and m["worker_sha256"]==F.WORKER_SHA,"ARCHIVE_CONFIG")
    end=m["terminal"]["terminal_tick"]
    census,_=P.native_rows(files,end)
    samples=[Counter() for _ in range(8)];readers=[Counter() for _ in range(8)]
    first_s=[None for _ in range(8)];first_r=first_s.copy()
    pending,last=None,None
    for s,row in sorted(census.items()):
        k=row["native_kind"]; a=F.hexa(row["address_hex"])
        if k=="S":
            ch=a&7
            row["command_hex"]=f"{a:02X}";samples[ch][row["pc_hex"]+":"+row["command_hex"]]+=1
            if first_s[ch] is None:first_s[ch]=row
            pending,last=ch,None
        elif k=="C":pending,last=None,pending
        elif k=="R" and a==3 and last is not None:
            readers[last][row["pc_hex"]]+=1
            if first_r[last] is None:first_r[last]=row
            last=None
    speeds=[r for _,r in F.csvrows(files[SPEED],"cycle;pc;word4472_raw;cd_raw;timer1;timer2")]
    clocks=Counter(l.split(";")[1] for l in F.lines(files["input_tape.csv"]))
    phase=[r for _,r in F.csvrows(files["observed/trace.csv"],F.TRACE)]
    values=Counter(r["word4472_raw"] for r in speeds)
    p23=[l for l in F.lines(files["input_tape.csv"]) if ";P23;" in l]
    return {
        "schema":"motronic405-unchanged-stock-input-census.v1",
        "source_type":"PREVIOUS_VERIFIED_HOST_ARCHIVE_NOT_NEW_EXECUTION",
        "calibration_write":False,"physical_units":"UNKNOWN","external_transport":"NONE",
        "rom_sha256":F.ROM_SHA,"mask_sha256":F.MASK_SHA,"observer_sha256":F.WORKER_SHA,"renderer_sha256":F.RENDERER_SHA,
        "source_archives":{
            "native_observer":{"sha256":F.SOURCE_SHA,"member_hashes":source,
               "line_refs":{"whitelist_and_mux_disabled":"src/bench_bounded.cpp:74-86",
                   "apply_and_passive_output":"src/bench_bounded.cpp:99-106,120-131",
                   "ADC_sampling_and_pack":"src/core58.inc:81-85,158-159",
                   "P23_effect":"src/core58.inc:171-173"}},
            "isolated_scanner_v36":{"report_sha256":"8c18467e0ea127e7e47794dce758338e3a6ca3cd55643c572ecdacd05ab2af45",
                "b25_csv_gz_sha256":"2e626513c5baf6b9b4bacfeda9c104294ffb6df6d249b51aac4ccb35eea3d6c7",
                "scope":"Two scanned rings per test, isolated not whole motor."},
            "P05_crank_4472_hso":{"zip_sha256":"93472358aa79b7d0c9c37b044f01a31e6e97b1652b3f4fa9faebb4bc6b8396c0",
                "source_member":"v2-variable-b25/speed.csv","scope":"Distinct worker/harness, not a dynamic RPM scheduler in Full Online."},
            "DOT36_phase":{"zip_sha256":"47fd1da2067e26d3a0f3c7b750121d5ccc5842e6d0e9940231b1a35c198044bf",
                "source_member":"README.md","scope":"Distinct harness; synthetic phase acquisition with selected timings only."},
            "P04_ADC2_fault":{"zip_sha256":"f2e784fd0e4f121723cc6b0696ff4e07790e46e89a4f9ee8b6996c39ec2e42b9",
                "source_member":"README.md","scope":"Different long fault-oriented scenarios; not assumed for current short midrange."},
        },
        "reference_capture":{"receipt":expected,"reference_scenario":cfg,"tape_event_counts":dict(clocks),
                             "time_basis":"MODEL_CYCLES","rom_static_adc2_route":proof},
        "accepted_before_run":{"adc_channels":[*range(8)],"initial_raw10":[0,1023],
            "steps_adc_only_max":32,"no_duplicate_cycle_plus_adc":True,"can_alter_during_running_vm":False,
            "host_horizon_model_cycles":[2_000_000,12_000_000],"host_input_tape_rows_max":30_000,
            "rpm_model_host":[[0,0],[500,6500]],"rpm_model_existing_editor":[500,6500],
            "phase_enabled_is_boolean":True,"additional_user_tape_events":"NOT_ACCEPTED"},
        "adc_channels":[{"channel":ch,"archived_samples":sum(samples[ch].values()),
            "archived_sample_pc_commands":dict(samples[ch]),"archived_completed_high_reads":dict(readers[ch]),
            "first_archived_sample":first_s[ch],"first_archived_high_read":first_r[ch],"scope":STATIC_SCOPE[ch]}
            for ch in range(8)],
        "rpm":{"constant_setting_at_render":True,"conditional_clock_normalization_hz":8_000_000,
            "first_edge_offset":120_000,"crank_positions":120,"actual_hsi1_edges_per_full_group":116,
            "hsi1_enabled_at_zero_rpm":False,"reference_speed_descriptor":F.descriptor({SPEED:files[SPEED]}),
            "reference_speed_record_count":len(speeds),"reference_word4472_raw_values":dict(values),
            "first_reference_speed":speeds[0],"last_reference_speed":speeds[-1],"physical_engine_rpm":"NOT_MEASURED",
            "scheduled_variable_rpm_supported":False},
        "phase":{"mode":"synthetic_external_P23_gate_per_other_group_when_rpm_nonzero",
            "disabling_mode":"start high, omit synthetic pulses","reference_tape_p23_records":len(p23),
            "reference_tape_p23_low_pulses":sum(r.endswith(";0") for r in p23),
            "reference_snapshots_with_A8_bit6":sum((int(r["A8"])&64)!=0 for r in phase),
            "phase_lock":"NOT_QUALIFIED","physical_cam_timing":"UNKNOWN"},
    }

if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    for n in ("capture","trusted-receipt","observer-source","rom"):p.add_argument("--"+n,type=Path,required=True)
    a=p.parse_args()
    print(F.canonical(audit(a.capture,a.trusted_receipt,a.observer_source,a.rom)).decode("ascii"),end="")
