#!/usr/bin/env python3
"""Verify the exact historical Zero Cal archive without extracting or executing it."""
import argparse
from collections import Counter
import hashlib
import io
import json
from pathlib import Path
import re
import zipfile

ARCHIVE_SHA = "df6d568bd8e8c0495afd63ef32656b5a4012771b13ca51817c5483ea62c721a7"
ROM = "f0ddb26d396827a4e8e8911abcc824057a2149f74b69284499ce6bb1d63f88fb"
MASK = "5923ed1baf97bf52dcd9b01f62e9414239412af846ad310ae63c539a473e61b8"
CASE = "ZERO_CAL_14400"
RUNS = {
    "pilot": ("ZERO_CAL_14400_CADENCE_PROBE", 4, "5aafdf98c67d94a0891b837446646457de523fdea1c205dec40698317abc2880"),
    "long": ("ZERO_CAL_14400_VIRTUAL_DME31_60S", 96, "cba35d9cbe7ae87d686397815f78d33aae613e3d14ff29add741e5bde39989c7"),
}
JOBS = ("STATUS_MOTORDREHZAHL", "STATUS_MOTORTEMPERATUR")
MODEL_HZ, PERIOD = 8_000_000, 5_200_000


def hash256(data):
    return hashlib.sha256(data).hexdigest()


def need(ok, reason):
    if not ok:
        raise ValueError(reason)


def pinned_archive(payload):
    need(len(payload) <= 2**20 and hash256(payload) == ARCHIVE_SHA, "ZERO_CAL_EXACT_ARCHIVE_HASH")
    with zipfile.ZipFile(io.BytesIO(payload)) as z:
        names = z.namelist()
        need(len(names) == len(set(names)) and sum(f.file_size for f in z.infolist()) <= 4 * 2**20,
             "UNIQUE_BOUNDED_MEMBERS")
        items = [line.split(maxsplit=1) for line in z.read("SHA256SUMS.txt").decode("ascii").splitlines()]
        manifest = {name: digest for digest, name in items}
        need(set(manifest) == set(names) - {"SHA256SUMS.txt"} and len(manifest) == len(items),
             "COMPLETE_MANIFEST")
        blobs = {k: z.read(k) for k in manifest}
        need(all(hash256(blobs[k]) == digest for k, digest in manifest.items()), "MEMBER_HASH")
    return blobs


def verify_rows(rows, opened, closed, count, wire):
    need(type(opened) is int and type(closed) is int and 0 < opened < closed, "SAME_RUN_BOUNDARY")
    need(len(rows) == count, "COMPLETE_NAMED_REPLY_COUNT")
    last_rx, last_wire = opened, -1
    seen = Counter()
    for i, row in enumerate(rows):
        due, applied, rx = (row[k] for k in ("slot_due_model_tick", "slot_native_tick", "rx_end_tick"))
        first, last = row["wire_indices"]
        need(row["index"] == i and row["sequence"] == 2 + 2 * i and row["epoch"] == 1 and row["phase"] == "FRESH",
             "ORDERED_SEQUENCE_AND_EPOCH")
        need(row["job"] == JOBS[i % 2], "NAMED_RPM_AND_ECT_ONLY")
        need(all(type(v) is int for v in (due, applied, rx)) and
             due == opened + (i + 1) * PERIOD and last_rx < applied < rx < closed and 0 <= applied - due <= 512,
             "FRESH_RESPONSE_INSIDE_SLOT_AND_CLOSE")
        need(type(first) is int and type(last) is int and last_wire < first <= last < len(wire),
             "NO_WIRE_REUSE_OR_MISSING")
        window = wire[first:last + 1]
        need(applied < window[0][1] and window[-1][1] == rx, "WIRE_TIMES")
        need(bytes(x[2] for x in window) == bytes.fromhex(row["native_frame_hex"]), "COMPLETE_ARCHIVED_FRAME")
        seen[row["job"]] += 1
        last_rx, last_wire = rx, last
    return [seen[k] for k in JOBS]


def verify_case(blobs, mode):
    profile, count, worker = RUNS[mode]

    def get(name):
        return blobs[mode + "/" + name]

    def parsed(name):
        return json.loads(get(name))

    receipt = parsed("Fresh_Profile_Receipt.json")
    registration = parsed("Fixed_Profile_Registration.json")
    attestation = parsed("Native_Sealed_Attestation.json")
    observed = receipt["observed"]
    run = receipt["run_id"]
    need(isinstance(run, str) and re.fullmatch("[a-f0-9]{32}", run) is not None and
         observed["run_id"] == attestation["run_id"] == run, "ONE_ARCHIVED_RUN")
    need(receipt["registered_case"] == observed["registered_case"] == attestation["case"] ==
         registration["registered_case"] == CASE and receipt["profile"] == observed["profile"] ==
         registration["profile"] == profile, "EXACT_REGISTERED_PROFILE")
    need(receipt["rom_sha256"] == observed["rom_sha256"] == attestation["rom_sha256"] ==
         registration["plan"]["rom_sha256"] == ROM and receipt["mask_sha256"] ==
         observed["mask_sha256"] == attestation["mask_sha256"] == registration["plan"]["mask_sha256"] == MASK and
         receipt["native_worker_sha256"] == observed["worker_sha256"] ==
         attestation["native_worker_sha256"] == worker, "EXACT_READ_ONLY_PINS")
    need(receipt["fresh_profile_registration_sha256"] == hash256(get("Fixed_Profile_Registration.json")) and
         receipt["raw_trace_sha256"] == hash256(get("native_primary.log")) and
         receipt["native_stdout_sha256"] == hash256(get("capture/stdout.log")) and
         observed["fixture_sha256"] == attestation["input_tape_sha256"] == hash256(get("sealed_fixture.json")),
         "PRIMARY_ARTIFACT_LINKS")
    need(registration["registered_in_new_local_sandbox_only"] is True and
         registration["existing_profile_admission_changed"] is False and
         registration["same_guard_environment_and_resource_limits"] is True and
         all(attestation[k] is True for k in ("caps_all_zero", "readonly_case_and_usr", "no_new_privs",
                                             "within_guest_model_only")) and
         attestation["workspace_visible"] is False and attestation["host_tty"] is False and
         attestation["external_client_bytes"] == 0 and attestation["exposed_device_nodes"] == [] and
         attestation["network_creation_blocked"] ==
             dict.fromkeys(("AF_INET", "AF_INET6", "AF_UNIX", "socketpair"), "EPERM") and
         attestation["native_exec"] == "same_process_already_guarded" and attestation["seccomp_mode"] == 2,
         "HISTORICAL_ISOLATION")
    lines = get("native_primary.log").decode("ascii").splitlines()
    closed = observed["close_model_tick"]
    opened = observed["full_id_model_tick"]
    counters = observed["source_counters"]
    need(receipt["result"] == observed["result"] == "PASS" and receipt["native_exit"] == 0 and
         observed["native_run_same_guest"] is True and observed["no_hardware_or_mutations"] is True and
         observed["fresh_data_after_close"] is False and lines[-1].split(",")[:3] ==
             ["END", "NATIVE_CLOSED", str(closed)] and counters["tick"] == closed and
         [k.split(",")[0] for k in lines].count("END") == 1, "CONFIRMED_ARCHIVED_OFF")
    need(all(counters[k] == 0 for k in ("collision", "drops", "hsi_drops", "overrun", "resets", "watchdog")) and
         counters["immutable"] == 1 and counters["opportunities"] == receipt["observations"] == count and
         counters["native_wire"] == counters["uart_store"] and
         counters["queued"] == counters["received"] == counters["stops"], "COMPLETE_IMMUTABLE_SEALED_RUN")
    wire = [tuple(map(int, x.split(",")[1:])) for x in lines if x.startswith("WIRE,")]
    need(len(wire) == counters["native_wire"] and all(row[0] == i for i, row in enumerate(wire)),
         "COMPLETE_WIRE_INDEX")
    rpm, ect = verify_rows(observed["reads"], opened, closed, count, wire)
    need(observed["samples"][JOBS[0]]["fresh"] == rpm and observed["samples"][JOBS[1]]["fresh"] == ect and
         observed["ID_to_CLOSE_model_ticks"] == closed - opened and
         abs(observed["ID_to_CLOSE_model_s"] - (closed - opened) / MODEL_HZ) < 1e-10 and
         (mode != "long" or closed - opened >= 60 * MODEL_HZ), "AGGREGATE_MATCHES_PRIMARY")
    summary = {"profile": profile, "namedRpm": rpm, "namedCoolant": ect,
               "modelSeconds": round((closed - opened) / MODEL_HZ, 6), "archivedOff": True}
    return summary, run


def verify(payload):
    blobs = pinned_archive(payload)
    probe, a = verify_case(blobs, "pilot")
    long, b = verify_case(blobs, "long")
    need(a != b and json.loads(blobs["long/Fresh_Profile_Receipt.json"])["prior_cadence_probe"] ==
         a, "PROBE_IS_SEPARATE_PREREQUISITE")
    # Do not return raw bytes, run IDs, observation values, or a live capability.
    return {"schema": "studio-zero-cal-archive-summary/v1", "source": "ARCHIVE",
            "runtime": "UNAVAILABLE", "profile": CASE, "modelClockHz": MODEL_HZ,
            "archiveSha256": ARCHIVE_SHA, "runs": [probe, long]}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("archive", type=Path)
    parser.add_argument("--check-summary", type=Path)
    args = parser.parse_args()
    try:
        with args.archive.open("rb") as src:
            summary = verify(src.read(2**20 + 1))
        if args.check_summary is not None:
            need(json.loads(args.check_summary.read_bytes()) == summary, "DISPLAY_SUMMARY_DIFFERS")
        print(json.dumps(summary, indent=2, ensure_ascii=False))
    except (ValueError, OSError, KeyError, TypeError, IndexError, zipfile.BadZipFile) as e:
        parser.exit(1, "ARCHIVE_REFUSED: " + str(e) + "\n")
