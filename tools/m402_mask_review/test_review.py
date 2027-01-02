#!/usr/bin/env python3
"""Real archived EXTERNAL ROMs; deliberately synthetic internal *evidence*
only to exercise consistency gates, never supplied as a 402 firmware.
"""
import hashlib
import json
import os
import pathlib
import subprocess
import sys
import tempfile
import zlib

HERE = pathlib.Path(__file__).resolve().parent
ROOT = HERE.parents[1]
REVIEW = HERE / "review.py"
MANIFEST = ROOT / "studio/app/data/402_manifest.json"
PHOTOS = ("label.jpg","board-top.jpg","board-bottom.jpg","cpu-mark.jpg")
REPORTS = ("read1.txt","read2.txt","reference-evidence.txt")

def digest(b):
    return hashlib.sha256(b).hexdigest()

def filehash(p):
    return digest(p.read_bytes())

def dump(p,d):
    p.write_text(json.dumps(d,indent=2),encoding="utf-8")

def fixture(case, ext, sw):
    # Arbitrary non-executable test bytes, not an MCU image or inferred mask.
    dummy = bytes((i*7+i//253)%256 for i in range(8192))
    note = "SYNTHETIC_TEST_NOT_REAL_ECU"
    ident = {"hardware":"0261200402","software":sw,"board_id":"TEST_BOARD",
             "cpu_family":"MCS-96","cpu_model":"83C196KB","cpu_marking":"TEST_ONLY",
             "rom_code":"TEST_ONLY","clock_hz":12000000,"region":"internal_mask_rom"}
    (case/"external.bin").write_bytes(ext)
    for name in ["mask-read1.bin","mask-read2.bin"]:
        (case/name).write_bytes(dummy)
    for name in PHOTOS:
        # Container-signature placeholders intentionally not photographs.
        (case/name).write_bytes(b"\xff\xd8"+name.encode()+note.encode()+b"\xff\xd9")
    for name in REPORTS:
        (case/name).write_text(note+" "+name,encoding="utf-8")
    cur = {"schema":"m402-mask-case-v1",**ident,"authorized":True,"external_sha256":digest(ext),
           "evidence_sha256":{n:filehash(case/n) for n in PHOTOS+REPORTS[:2]},
           "read_events":[{"id":f"TEST_{i}","instrument":"TEST_FIXTURE",
                           "utc":f"2027-01-01T00:00:0{i}Z","report":REPORTS[i-1],"sha256":digest(dummy)}
                          for i in (1,2)]}
    ref = {"schema":"m402-mask-reference-v1",**ident,"independent_known_reference":True,
           "external_sha256":digest(ext),"mask_sha256":digest(dummy),"reference_id":"TEST_SYNTHETIC_NOT_QUALIFIED",
           "reference_evidence_sha256":filehash(case/REPORTS[-1]),
           "checksum":{"method":"crc32_ieee","hex":f"{zlib.crc32(dummy)&0xffffffff:08x}"}}
    dump(case/"identity.json",cur);dump(case/"reference.json",ref)
    return cur,ref

def snapshot(case):
    return {p.name:(p.is_symlink(),str(os.readlink(p)) if p.is_symlink() else filehash(p),p.stat().st_size)
            for p in case.iterdir() if p.is_file()}

def check(case, code, reason=None):
    before=snapshot(case)
    r=subprocess.run([sys.executable,str(REVIEW),str(case)],capture_output=True,text=True)
    assert r.returncode==code,(r.returncode,r.stdout,r.stderr)
    d=json.loads(r.stdout)
    assert d["status"]==("BLOCKED" if code==2 else "CONSISTENCY_OK_REVIEW_REQUIRED")
    assert d["worker_admission"] is False and d["cpu_executed"] is False and d["engine"]=="NOT_RUN"
    assert d["provenance_verified"] is False
    if reason is not None:
        assert d["reason"]==reason,(reason,d)
    assert snapshot(case)==before, "Read-only tool changed input files"
    return d

def main(archive):
    archive=pathlib.Path(archive)
    recs=json.loads(MANIFEST.read_text(encoding="utf-8"))
    assert len(recs)==23
    for r in recs:
        ext=(archive/r["path"]).read_bytes()
        assert digest(ext)==r["sha"]
        with tempfile.TemporaryDirectory() as td:
            c=pathlib.Path(td)
            fixture(c,ext,r["sw"])
            d=check(c,3)
            assert d["software"]==r["sw"] and d["external_bytes"]==len(ext)
            assert d["external_normalized_sha256"]==r.get("imageSha",r["sha"])
    print("PASS all 23 genuine archived external containers: synthetic receipts remain REVIEW_REQUIRED, never native admission")

    r=recs[0]
    ext=(archive/r["path"]).read_bytes()
    def run(name,reason,change):
        with tempfile.TemporaryDirectory() as td:
            c=pathlib.Path(td);case,ref=fixture(c,ext,r["sw"])
            change(c,case,ref)
            dump(c/"identity.json",case);dump(c/"reference.json",ref)
            check(c,2,reason)
        print("PASS reject",name,reason)
    def alter(c,a,b,file,fn):
        p=c/file;p.write_bytes(fn(p.read_bytes()))
    run("missing report","MISSING_OR_UNREADABLE_FILE",lambda c,a,b:(c/REPORTS[0]).unlink())
    run("wrong external identity","EXTERNAL_NOT_402",lambda c,a,b:alter(c,a,b,"external.bin",lambda d:d[:0x7e16]+b"0000000000"+d[0x7e20:]))
    run("altered external with same labels","EXTERNAL_NOT_EXACT_CATALOG_INPUT",lambda c,a,b:alter(c,a,b,"external.bin",lambda d:bytes([d[0]^1])+d[1:]))
    run("non-identical 64K mirror","EXTERNAL_64K_NOT_EXACT_MIRROR",lambda c,a,b:(c/"external.bin").write_bytes(ext[:32768]+b"\x00"*32768))
    run("external EPROM as alleged mask","NOT_INTERNAL_EXTERNAL_SIZE",lambda c,a,b:(c/"mask-read1.bin").write_bytes(ext))
    run("short image","INTERNAL_EXPECTED_8192",lambda c,a,b:alter(c,a,b,"mask-read1.bin",lambda d:d[:-1]))
    run("slice of actual external","INTERNAL_IS_EXTERNAL_SLICE",lambda c,a,b:(c/"mask-read1.bin").write_bytes(ext[4096:12288]))
    run("blank mask","BLANK_OR_UNIFORM_INTERNAL",lambda c,a,b:(c/"mask-read1.bin").write_bytes(b"\xff"*8192))
    run("actual known 405 ROM","FOREIGN_MASK",lambda c,a,b:(c/"mask-read1.bin").write_bytes((ROOT/"firmware/7951/mask.bin").read_bytes()))
    run("actual known M17 ROM","FOREIGN_MASK",lambda c,a,b:(c/"mask-read1.bin").write_bytes((ROOT/"firmware/m17/mask.bin").read_bytes()))
    run("mismatched reads","INDEPENDENT_READS_DIFFER",lambda c,a,b:alter(c,a,b,"mask-read1.bin",lambda d:bytes([d[0]^1])+d[1:]))
    def linked(c,a,b):
        (c/"mask-read2.bin").unlink();os.link(c/"mask-read1.bin",c/"mask-read2.bin")
    run("hard-linked copies","READ_FILES_NOT_DISTINCT",linked)
    def symlinked(c,a,b):
        (c/"mask-read2.bin").unlink();os.symlink("mask-read1.bin",c/"mask-read2.bin")
    run("symlinked copy","NOT_REGULAR_FILE",symlinked)
    run("known reference absent","MISSING_PROVENANCE_ATTESTATION",lambda c,a,b:b.update(independent_known_reference=False))
    run("foreign board","REFERENCE_IDENTITY_MISMATCH",lambda c,a,b:b.update(board_id="OTHER_BOARD"))
    run("ROMless CPU","EXPECTED_MASK_CPU_CONTRACT_UNCONFIRMED",lambda c,a,b:(a.update(cpu_model="80C196KB"),b.update(cpu_model="80C196KB")))
    run("OTP CPU not factory mask","EXPECTED_MASK_CPU_CONTRACT_UNCONFIRMED",lambda c,a,b:(a.update(cpu_model="87C196KB"),b.update(cpu_model="87C196KB")))
    run("reference external mismatch","SHA256_MISMATCH",lambda c,a,b:b.update(external_sha256="0"*64))
    run("reference mask mismatch","SHA256_MISMATCH",lambda c,a,b:b.update(mask_sha256="0"*64))
    run("unproven checksum algo","INDEPENDENT_CHECKSUM_METHOD_REQUIRED",lambda c,a,b:b.update(checksum={"method":"historic_6521","hex":"6521"}))
    run("checksum mismatch","REFERENCE_CHECKSUM_MISMATCH",lambda c,a,b:b.update(checksum={"method":"sum16_unsigned_bytes","hex":"0000"}))
    run("missing image","MISSING_OR_UNREADABLE_FILE",lambda c,a,b:(c/PHOTOS[0]).unlink())
    run("photo hash mismatch","SHA256_MISMATCH",lambda c,a,b:a["evidence_sha256"].update({PHOTOS[0]:"0"*64}))
    def photo_duplicate(c,a,b):
        (c/PHOTOS[1]).write_bytes((c/PHOTOS[0]).read_bytes())
        a["evidence_sha256"][PHOTOS[1]]=filehash(c/PHOTOS[1])
    run("same photo relabelled","PHOTO_RECORDS_NOT_DISTINCT",photo_duplicate)
    def report_duplicate(c,a,b):
        (c/REPORTS[-1]).write_bytes((c/REPORTS[0]).read_bytes())
        b["reference_evidence_sha256"]=filehash(c/REPORTS[-1])
    run("same read report relabelled reference","EVIDENCE_REPORTS_NOT_DISTINCT",report_duplicate)
    run("read timestamp repeated","READ_EVENTS_NOT_INDEPENDENT_ORDER",lambda c,a,b:a["read_events"][1].update(utc=a["read_events"][0]["utc"]))
    run("reference points to same read ID","REFERENCE_OR_READ_ID_NOT_DISTINCT",lambda c,a,b:b.update(reference_id=a["read_events"][0]["id"]))
    print("PASS 27 negative cases; all source bytes unchanged; no 402 mask qualification or execution")

if __name__=="__main__":
    if len(sys.argv)!=2:
        raise SystemExit("Usage: test_review.py <exact archive root>")
    main(sys.argv[1])
