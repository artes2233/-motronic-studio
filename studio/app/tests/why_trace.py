"""Two explanations of the same drive, written apart: the notes of the bench (tools/worker12/why.inc) against tools/calculation_trace. Usage: why_trace.py WORKER [g++]"""
import pathlib, subprocess, sys, tempfile
ROOT = pathlib.Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / "tools/calculation_trace"))
from explain import Decoder, FW, HERE
worker = str(pathlib.Path(sys.argv[1]).resolve())
cxx = sys.argv[2] if len(sys.argv) > 2 else "g++"
with tempfile.TemporaryDirectory() as tmp:
    exe = pathlib.Path(tmp) / "trace.exe"
    subprocess.run([cxx, "-std=c++17", "-O2", "trace.cpp", "-o", str(exe)], cwd=HERE, check=True)
    raw = subprocess.run([str(exe), "warm", "18", "45"], cwd=FW, stdout=subprocess.PIPE, check=True, text=True, timeout=300).stdout
slots = Decoder().decode(raw, "warm")
p = subprocess.Popen([worker, "--rom", str(FW / "7951.bin"), "--mask", str(FW / "mask.bin")], stdin=-1, stdout=-1, text=True)
def c(t):
    p.stdin.write(t + "\n"); p.stdin.flush(); return p.stdout.readline().rstrip("\n")
assert c("WHY 1").startswith("SET_OK"); c("SET_COOLANT 82"); c("SET_AIR 22")
sparks = words = 0
for i, s in enumerate(slots):
    if i == 10: c("START_ENGINE")
    if i == 90: c("SET_PEDAL 18"); c("SET_LOAD 45")
    if i == 140: c("SET_PEDAL 100"); c("SET_LOAD 70")
    if i == 190: c("SET_PEDAL 0"); c("SET_LOAD 0")
    notes = c("RUN_SLOTS 1").split(" why=")[1].split(";")
    mine = [tuple(map(int, n[1:].split(",")[:3])) for n in notes if n[:1] == "S"]
    assert mine == [(e["raw"], e["target"], e["af"]) for e in s["spark"]], (i, mine, s["spark"]); sparks += len(mine)
    fuel = [int(n[1:].split(",")[1]) for n in notes if n[:1] == "f"]
    assert fuel == [e["raw"] for e in s["fuel"]], (i, fuel, [(e["raw"], e["cut"], e["start"]) for e in s["fuel"]]); words += len(fuel)
p.kill()
assert sparks > 1000 and words > 1000
print(f"PASS both explanations agree on {sparks} sparks and {words} injections")
