"""Control run of the previously supported early 276, with its exact factory calibration."""
import sys
import hashlib
import pathlib
import subprocess
import tempfile

rom, mask = map(pathlib.Path, sys.argv[1:])
for f, sha in [(rom, "c02ae83ed77a1f896307edce297d445ae7ae023e96bc4a4da0a0036840e02193"),
               (mask, "7091b4dea15a6c35b52609a3ac5db0f4f8196629f0bd2cd388b112c7e2396e62")]:
    assert hashlib.sha256(f.read_bytes()).hexdigest() == sha
here = pathlib.Path(__file__).resolve().parent
with tempfile.TemporaryDirectory() as tmp:
    exe = pathlib.Path(tmp) / "control_276"
    subprocess.run(["g++", "-std=c++17", "-O2", "-fsanitize=undefined", "-fno-sanitize-recover=all", str(here / "control_276_timed_adc.cpp"), "-o", str(exe)], check=True)
    def run(mode):
        log = subprocess.check_output([str(exe), str(rom), str(mask), mode], text=True)
        frames = {}
        for line in log.splitlines():
            if line.startswith("FRAME "):
                row = dict(x.split("=", 1) for x in line.split()[1:] if "=" in x)
                frames[int(row["idx"])] = {k: float(row[k]) for k in ["rpm", "ecu_rpm", "starter", "fuel_gs", "afr", "nm", "resets"]}
        print(mode, frames)
        assert frames and all(f["resets"] == 0 for f in frames.values())
        return frames
    d = run("drive")
    assert d[25]["rpm"] == 0 and d[25]["fuel_gs"] == 0
    assert d[75]["starter"] == 0 and d[75]["rpm"] > 700
    assert 650 < d[475]["rpm"] < 1100 and 13 < d[475]["afr"] < 16.5
    assert d[725]["rpm"] > 3000 and d[725]["fuel_gs"] > d[475]["fuel_gs"]
    assert d[925]["rpm"] == 0 and d[925]["fuel_gs"] == 0
    c = run("crank")
    assert c[50]["starter"] == 1 and c[50]["rpm"] > 100
    assert c[50]["ecu_rpm"] == 0 and c[50]["fuel_gs"] == 0
    assert c[200]["rpm"] == 0 and c[200]["fuel_gs"] == 0
    assert c[250]["starter"] == 0 and c[250]["rpm"] > 700
    assert 650 < c[550]["rpm"] < 1100
print("PASS: exact early 276 with timed ADC, start, drive, stop, CKP loss/recovery. Late 277/660/661 not run.")
