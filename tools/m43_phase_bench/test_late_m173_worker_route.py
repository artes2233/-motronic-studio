"""Actual worker entry point: exact stock late CPU and unchanged prior routes."""
import hashlib, pathlib, subprocess, sys
worker, baseline, romdir, early, mask, f413 = map(pathlib.Path,sys.argv[1:])
worker,baseline=worker.resolve(),baseline.resolve()
def cmd(exe, rom, data, *opts, expected=0, selected_mask=mask):
    p=subprocess.run([str(exe),"--rom",str(rom),"--mask",str(selected_mask),*opts],
                     input=data,text=True,capture_output=True,timeout=60)
    assert p.returncode==expected,(p.returncode,p.stdout,p.stderr)
    return p.stdout,p.stderr
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
files=[early,mask,f413,romdir/"KAT.BIN",romdir/"M43.BIN",romdir/"M43_KAT.BIN"]
before={p:sha(p) for p in files}
for name,board in [("KAT.BIN","660"),("M43.BIN","661"),("M43_KAT.BIN","661")]:
    rom=romdir/name
    data="RUN_CPU_STEPS 100\nSTATUS\nRUN_SLOTS 1\nSTART_ENGINE\nBYE\n"
    first,err=cmd(worker,rom,data,"--m173-board",board)
    auto,_=cmd(worker,rom,data)
    assert first==auto and not err
    lines=first.splitlines()
    assert len(lines)==6 and "instructions=0 cycles=0" in lines[0],lines
    assert "board="+board in lines[1] and "instructions=12 cycles=18" in lines[1]
    assert "stop=EXTERNAL_OUTPUT_UNMODELED" in lines[1] and "address=0xa081" in lines[1]
    assert "engine=NOT_RUN source=CPU_ONLY" in lines[1] and "ROM=UNCHANGED" in lines[1]
    assert lines[1]==lines[2] and lines[3:]==["ERR late_m173_engine_unavailable","ERR late_m173_engine_unavailable","BYE"]
    assert not any(s.startswith("FRAME ") for s in lines)
    _,err=cmd(worker,rom,"BYE\n","--m173-board","661" if board=="660" else "660",expected=2)
    assert "conflicting_profile" in err
    _,err=cmd(worker,rom,"BYE\n","--v8",expected=2)
    assert "conflicting_profile" in err
    _,err=cmd(worker,rom,"BYE\n",selected_mask=early,expected=2)
    assert "late_m173_image" in err
    print(name,lines[1])
_,err=cmd(worker,f413,"BYE\n","--m173-board","661",expected=2)
assert "unqualified_image" in err
data="SET_COOLANT 85\nSTART_ENGINE\nSLOT 75\nSLOT 100\nBYE\n"
opts=("--m17","m43b16,42c0,5fe0,4700,4bb0,17h")
new,_=cmd(worker,early,data,*opts);old,_=cmd(baseline,early,data,*opts)
assert new==old and "FRAME " in new
print("PASS exact early 276 normal worker output byte-equivalent to baseline")
data="SLOT 2\nBYE\n"
new,_=cmd(worker,f413,data);old,_=cmd(baseline,f413,data)
assert new==old and "FRAME " in new
print("PASS original 413 route normal worker output byte-equivalent to baseline")
assert all(sha(p)==before[p] for p in files)
print("PASS all input hashes unchanged")
