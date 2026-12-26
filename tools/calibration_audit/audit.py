"""Stock 7951: isolated experiments on the existing coupled 12 MHz worker."""
import argparse
import csv
import hashlib
import json
import math
import os
from pathlib import Path
import subprocess
import tempfile
from collections import Counter
from datetime import datetime, timezone

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
ROM = ROOT / "firmware/7951/7951.bin"
MASK = ROM.with_name("mask.bin")
MAPS = ROOT / "studio/app/data/maps.json"
PINS = {
    ROM: "57302f5be00760fae50a1a4e033a19ba7206b0709201f44d5e21f086f4536822",
    MASK: "5923ed1baf97bf52dcd9b01f62e9414239412af846ad310ae63c539a473e61b8",
    MAPS: "88c23d60ccd1d5d7370e2194cd88ebf3f8af5ec1244e0f5d3110eef5133aedbd",
}
METRICS = ("frames", "fuel_raw", "cut", "spark_deg", "load_ms", "ecu_rpm",
           "idle_target", "hso2_pct", "rpm", "afr", "net_Nm", "air_g_s", "ect_C")
STATUS = ("INVALID", "EFFECT_ECU", "MODEL_ONLY", "NO_CHANGE", "READ_ONLY",
          "PROTECTED", "NO_READ")
PHASES = {"key": 1, "start": 2, "idle": 6, "partial": 5, "full": 5,
          "lift": 8, "ac": 4, "maf_off": 4}


def require(ok, message):
    if not ok:
        raise ValueError(message)


def fingerprint():
    paths = list(PINS) + [HERE / "probe.cpp", HERE / "audit.py"]
    worker = ROOT / "tools/worker12"
    paths += [worker / "worker_12mhz_coupled_m50.cpp", *sorted(worker.glob("*.inc"))]
    frame = ROOT / "tools/vm_frame"
    paths += [frame / name for name in ("board404.inc", "board413.inc", "core404.inc",
                                        "core413.inc", "ms40/emu196.c")]
    hashes = {}
    for path in paths:
        data = path.read_bytes()
        if path.suffix != ".bin":
            data = data.replace(b"\r\n", b"\n")
        digest = hashlib.sha256(data).hexdigest()
        if path in PINS:
            require(digest == PINS[path], f"Unexpected SHA-256: {path}")
        hashes[path.relative_to(ROOT).as_posix()] = digest
    return hashes


def catalogue(items):
    result, used = {}, set()
    for m in items:
        i, bits = m["id"], m["bits"]
        require(1 <= i <= 502 and i not in result and bits in (8, 16), "Bad ID or bits")
        start = 0x8000 + m["addr"]
        size = m["rows"] * m["cols"] * (bits // 8)
        require(size > 0 and 0xea00 <= start < start + size <= 0xf99c, "Bad extent")
        addresses = range(start, start + size)
        require(used.isdisjoint(addresses), "Overlapping calibration bodies")
        used.update(addresses)
        note = m["note"].lower()
        locked = (m["group"] == "Служебные" or "не менять" in note or
                  "не читает" in note or i >= 500)
        step = 0 if locked else 2 if i in (27, 58) else 1
        result[i] = dict(id=i, title=m["title"], group=m["group"], proof=m["proof"],
                         kind="const" if m.get("const") else "map", bits=bits,
                         offset=m["addr"], address=f"0x{start:04X}", size=size,
                         step=step, observations=[])
    require(len(result) == 383 and len(used) == 3047, "Incomplete catalogue")
    return result


def plan(entries):
    return "".join(f"{i} {m['offset']+32768} {m['size']} {m['bits']//8} {m['step']}\n"
                   for i, m in entries.items())


def compare(a, b, changed):
    """Signed peak per channel, at one and the same relative time in A and B."""
    if not 1 <= changed <= len(a) or len(b) != len(a) or a[:changed-1] != b[:changed-1]:
        return "INVALID", {}
    peaks = {}
    for j, name in enumerate(METRICS):
        for k in range(changed - 1, len(a)):
            if j in (1, 2) and (not a[k][0] or not b[k][0]):
                continue  # last latch value is stale without a fresh frame
            x, y = a[k][j], b[k][j]
            d = y - x
            if abs(d) > max(1e-9, abs(peaks.get(name, {}).get("delta", 0))):
                peaks[name] = dict(delta=d, a=x, b=y, slot=k+1)
    if any(key in peaks for key in METRICS[:8]):
        return "EFFECT_ECU", peaks
    return ("MODEL_ONLY" if peaks else "NO_CHANGE"), peaks


def parse(raw, mode, entries):
    lines = iter(raw.splitlines())

    def take(tag, length):
        parts = next(lines, "").split()
        require(len(parts) == length + 1 and parts[0] == tag, f"Expected {tag}")
        return parts[1:]

    def samples(tag):
        rows = [list(map(float, take(tag, len(METRICS)))) for _ in range(10)]
        require(all(math.isfinite(x) for row in rows for x in row), "Non-finite data")
        return rows

    phases = [p for p, n in PHASES.items() for _ in range(n)]
    phases = phases[:{"warm": 35, "cold": 9, "smoke": 2}[mode]]
    records, timeline = {}, []
    for window, expected in enumerate(phases):
        name, start, pedal, brake = take("W", 4)
        require(name == expected and int(start) == window * 10, "Missing window")
        a = samples("A")
        timeline.append(dict(phase=name, start_ms=int(start)*40, pedal=int(pedal),
                             brake_Nm=int(brake), stock=a))
        seen = set()
        while True:
            line = next(lines, "")
            if line == "OK":
                break
            fields = line.split()
            require(len(fields) == 9 and fields[0] == "H", "Missing A2 confirmation")
            i, count, slot, pc, addr, tested, b_count, changed = map(int, fields[1:])
            m = entries[i]
            require(i not in seen and count > 0 and 1 <= slot <= 10 and
                    0 <= addr - int(m["address"], 16) < m["size"], "Bad read")
            seen.add(i)
            key = (name, i)
            expected_test = key not in records and m["step"] and name != "key"
            require(tested in (-1, 0, 1) and bool(tested) == bool(expected_test),
                    "Unexpected or missing B")
            if key not in records:
                obs = dict(mode=mode, phase=name, reads=0, first_ms=(int(start)+slot-1)*40,
                           pc=f"0x{pc:04X}", addr=f"0x{addr:04X}", rpm=a[slot-1][8],
                           pedal=int(pedal), brake_Nm=int(brake), window_ms=int(start)*40,
                           status="PROTECTED" if not m["step"] else "READ_ONLY", peaks={})
                records[key] = obs
                m["observations"].append(obs)
            obs = records[key]
            obs["reads"] += count
            if tested:
                obs.update(b_reads=b_count, changed_slot=changed, status="INVALID")
                if tested == 1:
                    b = samples("B")
                    obs["b"] = b
                    if b_count and changed >= slot:
                        obs["status"], obs["peaks"] = compare(a, b, changed)
    n, cycles = map(int, take("DONE", 2))
    require(n == len(phases) and cycles >= n * 4800000 and next(lines, None) is None,
            "Incomplete run")
    return dict(mode=mode, windows=n, cycles=cycles, timeline=timeline)


def summarize(entries):
    for m in entries.values():
        obs = m["observations"]
        m["reads"] = sum(o["reads"] for o in obs)
        m["tests"] = sum("b_reads" in o for o in obs)
        m["status"] = min((o["status"] for o in obs), key=STATUS.index, default="NO_READ")
    return dict(entries=len(entries), read=sum(m["reads"] > 0 for m in entries.values()),
                tested=sum(m["tests"] > 0 for m in entries.values()),
                experiments=sum(m["tests"] for m in entries.values()),
                protected=sum(not m["step"] for m in entries.values()),
                statuses=dict(Counter(m["status"] for m in entries.values())))


def export(folder, entries, sessions, hashes):
    summary = summarize(entries)
    data = dict(schema=1, summary=summary, sha256=hashes, metrics=METRICS,
                sessions=sessions, entries=list(entries.values()))
    raw = json.dumps(data, ensure_ascii=False, allow_nan=False, separators=(",", ":"))
    template = (HERE / "report.html").read_text(encoding="utf-8")
    page = template.replace("/*DATA*/null", raw.replace("<", r"\u003c"))
    folder.mkdir(parents=True, exist_ok=False)
    (folder / "audit.json").write_text(raw, encoding="utf-8")
    (folder / "index.html").write_text(page, encoding="utf-8")
    with (folder / "audit.csv").open("w", encoding="utf-8-sig", newline="") as f:
        writer = csv.writer(f, delimiter=";")
        keys = "id title group kind proof address size bits step".split()
        fields = ("mode phase status reads first_ms pc addr rpm pedal brake_Nm "
                  "window_ms b_reads changed_slot").split()
        writer.writerow(keys + fields + ["delta_" + k for k in METRICS])
        for m in entries.values():
            for o in m["observations"] or [dict(status="NO_READ", reads=0)]:
                writer.writerow([m[k] for k in keys] + [o.get(k, "") for k in fields] +
                                [o.get("peaks", {}).get(k, {}).get("delta", "") for k in METRICS])
    return summary


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--smoke", action="store_true", help="key-on and first 400 ms of cranking")
    p.add_argument("--out", type=Path, help="new directory, must not exist")
    p.add_argument("--cxx", default=os.environ.get("CXX", "g++"))
    args = p.parse_args()
    out = args.out or Path.cwd() / datetime.now(timezone.utc).strftime("audit7951-%Y%m%d-%H%M%S")
    require(not out.exists(), f"Directory already exists: {out}")
    hashes = fingerprint()
    entries = catalogue(json.loads(MAPS.read_text(encoding="utf-8")))
    sessions = []
    with tempfile.TemporaryDirectory() as tmp:
        exe = Path(tmp) / "probe.exe"
        subprocess.run([args.cxx, "-std=c++17", "-O2", "probe.cpp", "-o", str(exe)],
                       cwd=HERE, check=True)
        for mode in (["smoke"] if args.smoke else ["warm", "cold"]):
            run = subprocess.run([str(exe), ROM.name, MASK.name, mode], cwd=ROM.parent,
                                 input=plan(entries), text=True, stdout=subprocess.PIPE,
                                 check=True, timeout=1800)
            sessions.append(parse(run.stdout, mode, entries))
    require(fingerprint() == hashes, "Inputs changed during experiment")
    result = export(out, entries, sessions, hashes)
    print(result)
    print((out / "index.html").resolve())
    return 2 if result["statuses"].get("INVALID") else 0


if __name__ == "__main__":
    raise SystemExit(main())
