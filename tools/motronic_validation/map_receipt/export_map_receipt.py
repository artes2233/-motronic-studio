#!/usr/bin/env python3
"""Export a Studio 1.3.6 MapReceipt; no process, device or firmware execution."""
import argparse
import csv
import hashlib
import json
import os
import re
import sys
import tempfile
from pathlib import Path

COMMIT = "70f23055d0b7d2329079bcda3956cd8ccc26c70f"
B25 = "57302f5be00760fae50a1a4e033a19ba7206b0709201f44d5e21f086f4536822"
FREQUENCY = 8_000_000
WINDOW = 320_000
MAX_LINE = 32_768
HERE = Path(__file__).resolve().parent
HOST = (
    "host_rpm_milli", "host_maf_adc0_raw10", "host_tps_adc2_raw10",
    "host_ubatt_adc3_raw10", "host_o2_adc6_raw10",
    "host_iat_mux0_raw10", "host_ect_mux1_raw10", "host_pedal_percent",
)
RAM = tuple("guest_ram_" + i for i in ("CD", "D2", "D4", "AE", "44D8", "44D9", "44E2", "44E3"))
NOT_RECORDED = (
    "host_load_percent", "host_ignition_deg",
    "guest_rpm_measured", "guest_tps_adc2_raw10", "guest_load_decoded",
    "guest_iat_raw10", "guest_ect_raw10", "guest_ubatt_raw10", "guest_ignition_deg",
)
FIELDS = (
    "schema", "source_commit", "run_id", "ui_pid", "origin", "profile", "rom_sha256",
    "event", "source", "slot", "model_tick", "applied_tick",
    "input_revision", "input_request_lower_tick", "receipt_seq", "receipt_elapsed_ms",
    "map_id", "map_header_cpu_hex", "cell_cpu_hex", "cell_linear_zero_based",
    "pc_hex", "cell_raw_u8", "total_reads_of_map_this_slot", "calculated_effect",
    *HOST, *RAM, *NOT_RECORDED,
)
SCHEMA = "motronic.map-receipt-events/v1"


class Invalid(ValueError):
    pass


def need(ok, msg):
    if not ok:
        raise Invalid(msg)


def uint(s):
    need(re.fullmatch(r"[0-9]{1,19}", s) is not None, "bad integer")
    n = int(s)
    need(n < 2**63, "integer out of range")
    return n


def parse_frame(s, n, verb=None):
    a = s.split(" ")
    need(len(a) == n and (verb is None or a[0] == verb), f"bad {verb or 'worker input'} frame")
    return tuple(map(uint, a if verb is None else a[1:]))


def sha256(path):
    with Path(path).open("rb") as f:
        d = hashlib.sha256()
        for block in iter(lambda: f.read(1024**2), b""):
            d.update(block)
        return d.hexdigest()


def map_ranges():
    entries = tuple(
        (int(lo, 16), int(hi, 16), hdr)
        for lo, hi, hdr in re.findall(
            r"\{0x([0-9A-F]+),0x([0-9A-F]+)\}, // ([0-9A-F]+)",
            (HERE / "ranges.inc").read_text(encoding="ascii"),
        )
    )
    need(len(entries) == 99 and sum(hi - lo for lo, hi, _ in entries) == 1565, "bad bundled map index")
    return entries


class Journal:
    def __init__(self, args):
        self.args = args
        self.sha = hashlib.sha256()
        self.head = None
        self.prior = self.slot = self.steps = self.seq = self.request_rev = self.applied_rev = 0
        self.last_ms = -1
        self.last_pct = 0
        self.requests = {0: (0, None, -1)}
        self.off = False
        self.read_count = 0
        self.index = map_ranges()
        with args.rom.open("rb") as f:
            self.rom = f.read(32769)
        need(len(self.rom) == 32768, "reference ROM must be exactly 32768 bytes")
        self.rom_hash = hashlib.sha256(self.rom).hexdigest()
        if not args.fixture:
            need(args.studio and args.worker, "supply independently known Studio and production worker binaries")
            need(self.rom_hash == B25, "not exact pinned B25")
            self.studio_hash = sha256(args.studio)
            self.worker_hash = sha256(args.worker)
        self.lines = 0

    def records(self, stream):
        while line := stream.readline(MAX_LINE + 1):
            self.lines += 1
            need(len(line) <= MAX_LINE and line.endswith(b"\n"), "overlong or truncated TSV row")
            self.sha.update(line)
            enc = "utf-8-sig" if self.lines == 1 else "utf-8"
            a = line.decode(enc).rstrip("\r\n").split("\t")
            need(len(a) >= 6, "short TSV row")
            seq, rid, pid, ms, kind, *x = a
            self.ms = uint(ms)
            need(uint(seq) == self.seq and uint(pid) > 0 and self.ms >= self.last_ms, "receipt sequence/process time")
            self.last_ms = self.ms
            self.seq += 1
            self.pid = uint(pid)
            if self.head is None:
                need(kind == "OPEN" and len(x) == 6, "missing OPEN")
                self.open(rid, *x)
                continue
            need((rid, self.pid) == (self.head["run_id"], self.head["ui_pid"]), "foreign run/process")
            if kind == "INPUT":
                self.request(x)
            elif kind == "SLOT":
                yield from self.window(x)
            elif kind == "OFF":
                yield self.close(x)
            elif kind == "VIEW":
                # Deliberately never a source of input, RAM, or a fresh map read.
                need(len(x) == 10, "malformed VIEW")
            else:
                raise Invalid(f"unsupported record: {kind}")
        need(self.off and self.slot, "no acknowledged OFF or no completed slot")

    def open(self, rid, mode, platform, isolation, rom, studio, worker):
        need(re.fullmatch(r"[a-f0-9]{32}", rid) and platform == "Win32NT" and isolation == "isolated", "invalid OPEN identity")
        need(all(re.fullmatch(r"[a-f0-9]{64}", h) for h in (rom, studio, worker)), "invalid OPEN digests")
        need(rom == self.rom_hash, "reference ROM hash mismatch")
        if self.args.fixture:
            need(mode == "SYNTHETIC", "fixture must be explicitly marked SYNTHETIC")
        else:
            need(mode == "VM", "production mode requires a VM receipt")
            need(studio == self.studio_hash and worker == self.worker_hash, "Studio/worker SHA mismatch")
        self.head = {
            "schema": SCHEMA, "source_commit": COMMIT, "run_id": rid, "ui_pid": self.pid,
            "origin": "SYNTHETIC" if self.args.fixture else "VM_RECEIPT_UNATTESTED",
            "profile": "SYNTHETIC_FIXTURE" if self.args.fixture else "STOCK_B25",
            "rom_sha256": rom,
        }
        self.start_ms = self.ms
        self.studio_claim, self.worker_claim = studio, worker

    def request(self, x):
        need(not self.off and len(x) == 3, "bad INPUT or INPUT after OFF")
        rev, pct, lower = map(uint, x)
        need(rev == self.request_rev + 1 and pct <= 100 and pct != self.last_pct, "invalid INPUT revision or pedal")
        need(lower == self.prior, "INPUT lower bound does not match last completed slot")
        self.request_rev, self.last_pct = rev, pct
        self.requests[rev] = (pct, lower, self.seq - 1)

    def row(self, event, source, tick, rev=None, lower=None, applied_tick=None, **values):
        return {
            **dict.fromkeys(FIELDS), **self.head,
            "event": event, "source": source, "slot": self.slot, "model_tick": tick,
            "applied_tick": applied_tick, "input_revision": rev, "input_request_lower_tick": lower,
            "receipt_seq": self.seq - 1, "receipt_elapsed_ms": self.ms,
            "calculated_effect": "UNKNOWN", **values,
        }

    def window(self, x):
        need(not self.off and len(x) >= 5 and x[4] == "HITS", "bad SLOT or SLOT after OFF")
        rev, pedal = map(uint, x[:2])
        action, rpm, *adc = parse_frame(x[2], 8)
        slot, start, end, steps, rpm_echo, count, *ram = parse_frame(x[3], 15, "S")
        need(slot == self.slot and start == self.prior and steps > self.steps, "discontinuous slots, ticks or steps")
        need((slot + 1) * WINDOW <= end < (slot + 1) * WINDOW + 200, "bad end tick")
        need(action == 1 and rpm == rpm_echo <= 6_800_000 and all(v <= 1023 for v in adc) and all(v <= 255 for v in ram), "worker/frame mismatch")
        need(self.applied_rev <= rev <= self.request_rev and rev in self.requests, "foreign, future or superseded input revision")
        pct, lower, request_seq = self.requests[rev]
        need(pedal == pct and pedal <= 100 and request_seq < self.seq - 1 and (lower is None or lower <= start), "input not applied in this window")
        need(count <= 99 and count == len(x[5:]), "S/H count mismatch")
        reads, ids = [], set()
        for raw in x[5:]:
            k, n, t, pc, addr, value = parse_frame(raw, 7, "H")
            need(1 <= k <= 99 and k not in ids and 1 <= n <= 360000 and pc <= 65535, "timeout/repeat or invalid H")
            need(start <= t < end and slot >= 25 and rpm >= 40000, "map read before applied input or outside its completed slot")
            lo, hi, header = self.index[k - 1]
            need(lo <= addr < hi and self.rom[addr - 32768] == value, "H address outside map body or byte disagrees with pinned ROM")
            ids.add(k)
            reads.append((t, k, pc, addr, value, n, lo, header))
        # H records are collected by map ID, not necessarily by time.
        # The worker assigns input before stepping even if a read shares its start tick.
        yield self.row("INPUT_APPLIED", "HOST_STIMULUS_WORKER_SLOT", start, rev, lower, start,
                       **dict(zip(HOST, (rpm, *adc, pedal))))
        for t, k, pc, addr, value, n, lo, header in sorted(reads):
            yield self.row("MAP_READ", "VM_OPERAND_READ_SUMMARY", t, rev, lower, start,
                           map_id=k, map_header_cpu_hex="0x" + header, cell_cpu_hex=f"0x{addr:04X}",
                           cell_linear_zero_based=addr - lo, pc_hex=f"0x{pc:04X}", cell_raw_u8=value,
                           total_reads_of_map_this_slot=n)
        yield self.row("SLOT_SNAPSHOT", "VM_RAM_BYTES_AT_SLOT_END", end, rev, lower, start,
                       **dict(zip(RAM, ram)))
        self.read_count += count
        self.applied_rev, self.prior, self.steps = rev, end, steps
        self.slot += 1
        self.requests = {k: v for k, v in self.requests.items() if k >= self.applied_rev}

    def close(self, x):
        need(not self.off and len(x) == 1 and parse_frame(x[0], 3, "OFF") == (self.slot, self.prior), "bad OFF boundary or duplicate")
        self.off = True
        return self.row("OFF_ACK", "WORKER_OFF_ACK", self.prior)

    def summary(self, events):
        return {**self.head, "slots": self.slot, "read_summaries": self.read_count, "event_rows": events,
                "model_tick_hz": FREQUENCY, "model_seconds": self.prior / FREQUENCY,
                "studio_sha256": self.studio_claim, "worker_sha256": self.worker_claim,
                "journal_sha256": self.sha.hexdigest(), "native_run_proven_by_export": False,
                "unknown_channels": {k: "NOT_RECORDED" for k in NOT_RECORDED}}


def export(args):
    for c in args.require_channel:
        need(c in HOST + RAM + NOT_RECORDED, f"unsupported channel: {c}")
        need(c not in NOT_RECORDED, f"channel {c} not recorded in this format")
    output = (Path(str(args.out) + ".csv"), Path(str(args.out) + ".json"))
    need(not any(p.exists() or p.is_symlink() for p in output), "will not overwrite existing output")
    temp, published = [], []
    j = Journal(args)
    try:
        for p in output:
            temp.append(tempfile.NamedTemporaryFile(mode="w", encoding="utf-8", newline="", dir=p.parent, delete=False))
        csv_file, json_file = temp
        writer = csv.DictWriter(csv_file, fieldnames=FIELDS)
        writer.writeheader()
        json_file.write('{"events":[\n')
        n, tick = 0, 0
        with args.receipt.open("rb") as src:
            for row in j.records(src):
                need(row["model_tick"] >= tick, "internal ordering error")
                tick = row["model_tick"]
                writer.writerow({k: "UNKNOWN" if k in NOT_RECORDED else v for k, v in row.items()})
                json_file.write(("," if n else "") + json.dumps(row, ensure_ascii=False) + "\n")
                n += 1
        summary = j.summary(n)
        json_file.write('],"metadata":' + json.dumps(summary, ensure_ascii=False) + "}\n")
        for f in temp:
            f.close()
        for f, dst in zip(temp, output):
            # Link only validated output and refuse to overwrite it (including on a race).
            os.link(f.name, dst)
            published.append(dst)
        return summary
    except BaseException:
        for p in published:
            p.unlink(missing_ok=True)
        raise
    finally:
        for f in temp:
            f.close()
            Path(f.name).unlink(missing_ok=True)


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("receipt", type=Path)
    p.add_argument("--rom", required=True, type=Path)
    p.add_argument("--out", required=True, type=Path, help="output path prefix (new .csv and .json files)")
    p.add_argument("--studio", type=Path)
    p.add_argument("--worker", type=Path)
    p.add_argument("--fixture", action="store_true")
    p.add_argument("--require-channel", action="append", default=[])
    args = p.parse_args()
    try:
        data = export(args)
    except (ValueError, OSError) as e:
        print(f"REJECT: {e}", file=sys.stderr)
        return 2
    print(json.dumps({k: data[k] for k in ("run_id", "origin", "slots", "read_summaries", "event_rows")}))
    return 0


if __name__ == "__main__":
    sys.exit(main())
