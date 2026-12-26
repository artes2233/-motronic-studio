#!/usr/bin/env python3
"""Continuous soak test for worker_12mhz_coupled_m50 (M50B25 + 7951.bin + KW71)."""
import argparse, csv, subprocess, time

def parse_kv(line):
    out = {}
    for tok in line.strip().split()[1:]:
        if "=" in tok:
            k, v = tok.split("=", 1)
            out[k] = v
    return out

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--worker", required=True)
    ap.add_argument("--rom", required=True)
    ap.add_argument("--mask", required=True)
    ap.add_argument("--seconds", type=float, default=600.0)
    ap.add_argument("--csv", default="soak_7951_log.csv")
    args = ap.parse_args()

    proc = subprocess.Popen(
        [args.worker, "--rom", args.rom, "--mask", args.mask],
        stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, bufsize=1
    )
    def send(cmd):
        proc.stdin.write(cmd + "\n")
        proc.stdin.flush()
        return proc.stdout.readline().strip()

    kw_open = send("KW71_OPEN")
    print(f"KW71_OPEN -> {kw_open}")

    t0 = time.monotonic()
    profile = [(0, 12, 0), (1, 25, 0), (2, 45, 20), (3, 85, 40), (4, 12, 0)]
    rows, max_resets, max_wd = [], 0, 0
    step = 0
    try:
        while time.monotonic() - t0 < args.seconds:
            _, pedal, load = profile[step % len(profile)]
            send(f"SET_PEDAL {pedal:.2f}")
            send(f"SET_LOAD {load:.2f}")
            line = send("RUN_SLOTS 5")
            if line.startswith("FRAME "):
                kv = parse_kv(line)
                kv["wall_s"] = f"{time.monotonic() - t0:.2f}"
                rows.append(kv)
                max_resets = max(max_resets, int(kv.get("resets", 0)))
                max_wd = max(max_wd, int(kv.get("wd_resets", 0)))
            if step % 5 == 0:
                send("KW71_JOB 22")
            step += 1
    finally:
        send("BYE")
        proc.wait(timeout=5)

    if rows:
        keys = ["wall_s", "idx", "rpm", "tps", "air_gs", "fuel_gs", "afr", "ign", "nm", "ect", "vbatt", "ecu_cmd", "ecu_cyl", "ecu_wle", "ecu_stream", "resets", "wd_resets"]
        with open(args.csv, "w", newline="", encoding="utf-8") as f:
            w = csv.DictWriter(f, fieldnames=keys, extrasaction="ignore")
            w.writeheader()
            w.writerows(rows)

    status = "PASS" if (rows and max_resets == 0 and max_wd == 0) else "FAIL"
    print(f"SOAK_{status}: frames={len(rows)} max_resets={max_resets} max_wd_resets={max_wd} csv={args.csv}")
    raise SystemExit(0 if status == "PASS" else 1)

if __name__ == "__main__":
    main()
