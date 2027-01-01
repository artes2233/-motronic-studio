"""Safe ordinary reset diagnostic only. No engine, unknown external effects, or serial."""
import hashlib, pathlib, subprocess, sys, tempfile
worker, romdir, mask = map(pathlib.Path,sys.argv[1:])
worker=worker.resolve()
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def run(p,board="661",ref=None,expect=0,diagnostic=True,which_mask=mask):
    h=sha(p)
    args=[str(worker),"--rom",str(p),"--mask",str(which_mask)]
    if board is not None: args+=["--m173-board",board]
    if diagnostic:args+=["--m173-reset-prefix"]
    if ref is not None:args+=["--m173-reset-reference",str(ref)]
    out=subprocess.run(args,input="START_ENGINE\nRUN_CPU_STEPS 100000\nRUN_SLOTS 10\nBYE\n",
                       capture_output=True,text=True,timeout=10)
    assert out.returncode==expect,(out.returncode,out.stdout,out.stderr)
    assert sha(p)==h
    assert "FRAME " not in out.stdout
    if expect==0:
        assert len(out.stdout.splitlines())==1 and not out.stderr,out
        assert "status=UNQUALIFIED" in out.stdout and "engine=NOT_RUN" in out.stdout
        assert "ROM=UNCHANGED" in out.stdout and "source=DIAGNOSTIC_ONLY" in out.stdout
    return out.stdout.strip(),out.stderr.strip()
def check_mask_only(out):
    assert "instructions=5" in out and "stop=BEFORE_EXTERNAL_ROM" in out,out
def check_ordinary(out):
    assert "instructions=12 cycles=18" in out and "external_prefix=STOCK_BYTE_MATCH" in out
    assert "stop=BEFORE_FIRST_EXTERNAL_EFFECT" in out
stocks=[("KAT.BIN","660"),("M43.BIN","661"),("M43_KAT.BIN","661")]
stockHashes={romdir/n:sha(romdir/n) for n,_ in stocks}
for n,b in stocks:
    p=romdir/n
    check_mask_only(run(p,b)[0])
    out,_=run(p,b,p);check_ordinary(out);print(n,out)
reference=romdir/"M43.BIN"
with tempfile.TemporaryDirectory() as tmp:
    temp=pathlib.Path(tmp);p=temp/"synthetic.bin";stock=reference.read_bytes()
    # Explicit synthetic image: known mask, fabricated NON-ECU remainder.
    p.write_bytes(mask.read_bytes()+bytes([0xA5])*(65536-8192))
    check_mask_only(run(p)[0])
    out,_=run(p,ref=reference);check_mask_only(out);assert "external_prefix=MISMATCH" in out
    assert "unqualified_image" in run(p,expect=2,diagnostic=False)[1]
    # Synthetic exact ordinary footprint only; test nothing after boundary.
    x=bytearray(p.read_bytes())
    for lo,hi in [(0x20e0,0x20e3),(0x6600,0x660c)]:x[lo:hi]=stock[lo:hi]
    p.write_bytes(x);check_ordinary(run(p,ref=reference)[0])
    # One changed ordinary instruction must stop before leaving the mask.
    x[0x660a]^=1;p.write_bytes(x)
    check_mask_only(run(p,ref=reference)[0])
    assert "profile_required" in run(p,board=None,expect=2)[1]
    assert "wrong board" in run(p,board="660",ref=reference,expect=2)[1]
    assert "unqualified stock reference" in run(p,ref=p,expect=2)[1]
    assert "requires_prefix_mode" in run(p,ref=reference,diagnostic=False,expect=2)[1]
    x[0]^=1;p.write_bytes(x)
    assert "unverified image layout" in run(p,expect=2)[1]
    p.write_bytes(bytes(32768))
    assert "bad size" in run(p,expect=2)[1]
    wrong=temp/"wrongmask.bin";wrong.write_bytes(bytes(8192))
    assert "unqualified mask identity" in run(reference,which_mask=wrong,expect=2)[1]
assert all(sha(p)==h for p,h in stockHashes.items())
print("PASS exact stock and synthetic ordinary bounded reset, file hashes unchanged, normal admission unchanged, stdin commands never consumed")
