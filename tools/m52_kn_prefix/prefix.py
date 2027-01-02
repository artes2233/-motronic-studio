#!/usr/bin/env python3
"""Read-only bounded research interpreter; NOT a KN CPU or ECU launch."""
import argparse
import hashlib
import json
from pathlib import Path
import binascii

REF="771d3a02f169a09d5be160cbc56563faf6f9aeec"
INPUTS={
 "1429924 - EU 318ti Compact - fullread.bin":"7548921b1a714ce4eacc2c290f49807a07504daa3590755fd972d66fce3dfb1f",
 "1439322 - EU m5.2 - fullread.bin":"19b41b242d06b37c02afe789bd33407da08c86150bceac993c3e254ffdcbad69",
 "1430342 - USA z3 1.9L - fullread.bin":"20698906f7e56833e95459c43a99c2f9c6e92f61335a099b19549ece74fcc672",
}
# Intel 272258-002, sections 4.1.7.3, 13.5.4, appendix A. Kx/Jx/CA only.
def candidate_prefix(rom):
    pc=0x2080
    state={"pc":pc,"retired":0,"wd_first":False,"wd_clears":0,"trace":[]}
    if len(rom)!=131072:
        return dict(state,stop="WRONG_SIZE")
    if rom[0x2000:0x20a0] == b"\xff"*0xa0:
        return dict(state,stop="ERASED_CANDIDATE_RESET")
    for _ in range(8):
        if pc+3>0x10000:
            return dict(state,stop="UNMAPPED")
        op,imm,dst=rom[pc:pc+3]
        if op != 0xb1:
            return dict(state,stop="UNIMPLEMENTED_OPCODE",opcode=op)
        # LDB immediate is 3 bytes; direct SFR write. No unknown SFR side effect.
        state["trace"].append({"pc":pc,"opcode":"LDB immediate","dst":dst,"imm":imm,"retired":False})
        if dst!=0x0a:
            return dict(state,stop="UNMODELED_DESTINATION")
        if not state["wd_first"] and imm==0x1e:
            state["wd_first"]=True
        elif state["wd_first"] and imm==0xe1:
            state["wd_first"]=False
            state["wd_clears"]+=1
        else:
            return dict(state,stop="KX_WATCHDOG_SEQUENCE_UNQUALIFIED")
        state["trace"][-1]["retired"]=True
        state["retired"]+=1
        pc+=3
        state["pc"]=pc
    return dict(state,stop="BOUNDED_LIMIT")

def report(name,rom,profiles):
    sha=hashlib.sha256(rom).hexdigest()
    if len(rom)!=131072 or sha!=INPUTS[name]:
        raise ValueError("exact source identity mismatch")
    matches=[]
    for p in profiles:
        if p["id"] not in ("m52_40","m52_34","m52_23"): continue
        if all(rom[s["at"]:s["at"]+len(bytes.fromhex(s["hex"]))]==bytes.fromhex(s["hex"]) for s in p["sign"]):
            checks=[]
            for s in p["sums"]:
                assert s["kind"]=="x" and s["init"]==0
                calc=binascii.crc_hqx(rom[s["a"]:s["b"]],0)
                stored=int.from_bytes(rom[s["at"]:s["at"]+2],"big" if s["hi"] else "little")
                checks.append({"range":[s["a"],s["b"]],"stored":stored,"calculated":calc,"match":calc==stored})
            matches.append({"profile":p["id"],"checks":checks})
    expected={"1429924":"m52_34","1439322":"m52_40","1430342":"m52_23"}[name.split()[0]]
    if len(matches)!=1 or matches[0]["profile"]!=expected or len(matches[0]["checks"])!=2 or not all(c["match"] for c in matches[0]["checks"]):
        raise ValueError("source profile CRC qualification mismatch")
    result={"name":name,"sha256":sha,"bytes":len(rom),"profile_checks":matches,
            "kn_status":"BLOCKED_EXACT_KN_RESET_AND_BOARD_MAP",
            "candidate":candidate_prefix(rom)}
    assert hashlib.sha256(rom).hexdigest()==sha
    return result

def self_test():
    r=bytearray(b"\xff"*131072)
    assert candidate_prefix(r)["stop"]=="ERASED_CANDIDATE_RESET"
    r[0x2080:0x2086]=bytes.fromhex("B11E0AB1E10A")
    z=candidate_prefix(r)
    assert (z["retired"],z["wd_clears"],z["pc"],z["stop"])==(2,1,0x2086,"UNIMPLEMENTED_OPCODE")
    r[0x2084]=0xa1
    z=candidate_prefix(r)
    assert (z["retired"],z["wd_clears"],z["pc"],z["stop"])==(1,0,0x2083,"KX_WATCHDOG_SEQUENCE_UNQUALIFIED")
    r[0x2082]=0x14
    assert candidate_prefix(r)["retired"]==0
    assert candidate_prefix(b"")["stop"]=="WRONG_SIZE"

def main():
    a=argparse.ArgumentParser()
    a.add_argument("--source",type=Path,required=True)
    a.add_argument("--profiles",type=Path,required=True)
    args=a.parse_args()
    self_test()
    profiles=json.loads(args.profiles.read_text())
    reports=[report(n,(args.source/n).read_bytes(),profiles) for n in INPUTS]
    for r in reports:
        z=r["candidate"]
        if r["name"].startswith("1430342"):
            assert (z["retired"],z["pc"],z["wd_clears"],z["stop"])==(1,0x2083,0,"KX_WATCHDOG_SEQUENCE_UNQUALIFIED")
        else:
            assert z["retired"]==0 and z["stop"]=="ERASED_CANDIDATE_RESET"
    print(json.dumps(reports,indent=2,ensure_ascii=False))

if __name__=="__main__":
    main()
