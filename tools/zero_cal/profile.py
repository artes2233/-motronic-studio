#!/usr/bin/env python3
"""Offline, pinned Zero Cal reconstruction and ROM/RAM layout (no device I/O)."""
from __future__ import annotations

import argparse
import csv
import hashlib
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
PACK = ROOT / "firmware/7951"
DELTA = PACK / "zero_cal_delta.json"
MAPS = ROOT / "docs/verification/b25_7951_maps.csv"
FIELDS = ROOT / "studio/windows/v1.3.6/tests/fixtures/data/stock-scalars.json"
NAME = "7951_B25_DUAL_KLINE_BOOTWIN_ZERO_CAL"


def sha(data):
    return hashlib.sha256(data).hexdigest()


def require(ok, reason):
    if not ok:
        raise ValueError(reason)


def pins():
    return {line.split()[1]: line.split()[0]
            for line in (PACK / "SHA256SUMS.txt").read_text().splitlines()}


def pinned_stock(path):
    data = Path(path).read_bytes()
    require(len(data) == 32768 and sha(data) == pins()["7951.bin"],
            "WRONG_STOCK: supply exact firmware/7951/7951.bin")
    return data


def reconstruct(stock):
    require(len(stock) == 32768 and sha(stock) == pins()["7951.bin"], "WRONG_STOCK")
    delta = json.loads(DELTA.read_text())
    require(delta["source_sha256"] == sha(stock), "WRONG_DELTA_SOURCE")
    rom = bytearray(stock)
    end = 0
    for record in delta["segments"]:
        start = record["file_offset"]
        before, after = bytes.fromhex(record["before"]), bytes.fromhex(record["after"])
        require(end <= start and len(before) == len(after) and
                start + len(after) <= len(rom), "INVALID_DELTA_SEGMENT")
        require(rom[start:start + len(before)] == before, "DELTA_PRECONDITION")
        rom[start:start + len(after)] = after
        end = start + len(after)
    require(rom[0x6A00:0x799C] == stock[0x6A00:0x799C], "CAL_CHANGED")
    require(rom[0x7ACA:0x7ACD] == bytes.fromhex("e7 5b 02"), "Q_HOOK_PRESENT")
    require(rom[0x69E0] == 0x0C and rom[0x69E2] == 0xB1, "BAUD_OPCODE_CHANGED")
    require(rom[0x7DC6:0x7DD6] == b"\xff" * 16, "BOOT_SCAN_CHANGED")
    low = bytearray(rom)
    low[0x69E0] = 0x4D
    outputs = {NAME + ".bin": bytes(rom), NAME + "_2400.bin": bytes(low),
               "W27C512_STOCK_plus_BOOTWIN_ZERO_CAL_14400.bin": stock + rom}
    for name, data in outputs.items():
        require(sha(data) == pins()[name], "TARGET_SHA_MISMATCH: " + name)
    return outputs


def layout(stock):
    reconstruct(stock)
    def entry(identifier, offset, size, kind):
        cpu = offset + 0x8000
        copied = 0x6A00 <= offset and offset + size <= 0x799C
        ram = cpu - 0x9A00 if copied else None
        writable = copied and ram + size - 1 <= 0x5ECD
        return dict(id=identifier, rom_file_offset=offset, rom_cpu_address=cpu,
                    size_bytes=size, ram_address=ram, stock_hex=stock[offset:offset + size].hex(),
                    stock_sha256=sha(stock[offset:offset + size]),
                    access=("ALLOWED_MAP_BODY" if writable and kind == "map" else
                            "READ_ONLY" if copied else "UNPROVED"),
                    patch_window_writable=writable,
                    note=("RAW map body only; no axes/directory permission; no atomic table commit"
                          if kind == "map" else
                          "RAM copy location only; field live-edit semantics NOT qualified"))
    maps = []
    for row in csv.DictReader(MAPS.read_text(encoding="utf-8-sig").splitlines(), delimiter=";"):
        begin = int(row["Начало_CPU"], 16)
        end = int(row["Конец_CPU_не_включая"], 16)
        size = int(row["Строки"]) * int(row["Столбцы"]) * int(row["Байт_на_ячейку"])
        require(end - begin == size, "MAP_GEOMETRY")
        record = entry(int(row["ID"]), begin - 0x8000, size, "map")
        require(record["stock_sha256"] == row["SHA256_тела"], "MAP_STOCK_BODY")
        maps.append(record)
    fields = []
    for row in json.loads(FIELDS.read_text(encoding="utf-8"))["entries"]:
        record = entry(row["id"], row["file_offset"], row["width_bytes"], "field")
        require(record["rom_cpu_address"] == row["cpu_address"] and
                record["stock_hex"] == row["variants"]["b25"]["rom_bytes_hex"],
                "FIELD_STOCK_BODY")
        fields.append(record)
    require(len(maps) == 99 and sum(m["size_bytes"] for m in maps) == 1565, "MAP_COUNT")
    require(len(fields) == 51, "FIELD_COUNT")
    return dict(schema="motronic.zero_cal.layout.v1", profile="ZERO_CAL",
                source="PINNED_TARGET_BYTE_DELTA_NOT_RECOVERED_ASSEMBLER",
                stock_sha256=sha(stock), target_sha256=pins()[NAME + ".bin"],
                baud_variants={"14400": pins()[NAME + ".bin"],
                               "2400": pins()[NAME + "_2400.bin"]},
                calibration=dict(file_start=0x6A00, file_end_exclusive=0x799C,
                                 ram_start=0x5000, size_bytes=3996),
                read_window=[0x5000, 0x5F9B], write_window=[0x5000, 0x5ECD],
                sources_lf_sha256={p.relative_to(ROOT).as_posix():
                    sha(p.read_text(encoding="utf-8").encode("utf-8"))
                    for p in (MAPS, FIELDS, DELTA)},
                maps=maps, fields=fields,
                integrity={"file_identity": "SHA256SUMS.txt",
                           "transport": "request XOR; response SUM8 (not cryptographic)",
                           "firmware_checksum_reset_watchdog": "NOT_RUN_NEW_QUALIFICATION_REQUIRED",
                           "native_profile": "BLOCKED_NATIVE_PROFILE"},
                fallback={"kw71": "New power cycle without A5; Q forbidden",
                          "ram_revert": "Read-back bytes only; NOT adaptation/state rollback",
                          "banked_eprom": "stock+ZeroCal image identity only; board/A15/recovery NOT_RUN",
                          "persistence": "RAM writes not EPROM programming; no persistence guarantee"})


def dump(value):
    return json.dumps(value, ensure_ascii=False, indent=2) + "\n"


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--stock", type=Path, default=PACK / "7951.bin")
    parser.add_argument("--out-dir", type=Path, required=True,
                        help="New output directory, never the committed firmware directory")
    args = parser.parse_args()
    # Refuse overwriting inputs/evidence; a new directory is a deliberate output.
    stock = pinned_stock(args.stock)
    outputs = reconstruct(stock)
    manifest = layout(stock)
    args.out_dir.mkdir(parents=True, exist_ok=False)
    for name, data in outputs.items():
        (args.out_dir / name).write_bytes(data)
        print(f"PASS {name} {len(data)} B sha256={sha(data)}")
    (args.out_dir / "zero_cal_manifest.json").write_text(dump(manifest), encoding="utf-8", newline="\n")
    print("PASS layout: 99 maps / 1565 body bytes; 51 separate read-only fields")
    print("BLOCKED_NATIVE_PROFILE; hardware/serial/reset/fallback NOT_RUN")


if __name__ == "__main__":
    main()
