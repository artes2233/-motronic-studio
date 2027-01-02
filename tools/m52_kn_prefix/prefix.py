#!/usr/bin/env python3
"""Read-only bounded research interpreter; NOT a KN CPU or ECU launch."""
import argparse
import hashlib
import json
from pathlib import Path
import binascii
from watchdog_evidence import observe as observe_watchdog

from source_identity import REF, INPUTS, PROFILE_BY_NAME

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
    expected=PROFILE_BY_NAME[name.split()[0]]
    if len(matches)!=1 or matches[0]["profile"]!=expected or len(matches[0]["checks"])!=2 or not all(c["match"] for c in matches[0]["checks"]):
        raise ValueError("source profile CRC qualification mismatch")
    result={"name":name,"sha256":sha,"bytes":len(rom),"profile_checks":matches,
            "kn_status":"BLOCKED_EXACT_KN_RESET_AND_BOARD_MAP",
            "candidate":candidate_prefix(rom),
            "watchdog_evidence":observe_watchdog(rom, expected)}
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
    reports=[]
    for n in INPUTS:
        path=args.source/n
        source=path.read_bytes()
        reports.append(report(n,source,profiles))
        if path.read_bytes()!=source:
            raise RuntimeError("input modified during observation")
    for r in reports:
        z=r["candidate"]
        if r["name"].startswith("1430342"):
            assert (z["retired"],z["pc"],z["wd_clears"],z["stop"])==(1,0x2083,0,"KX_WATCHDOG_SEQUENCE_UNQUALIFIED")
        else:
            assert z["retired"]==0 and z["stop"]=="ERASED_CANDIDATE_RESET"
    # New static evidence never grants a KN runtime path.
    assert all(r["watchdog_evidence"]["kn_watchdog_semantics"]=="UNKNOWN"
               and r["watchdog_evidence"]["native_cpu"]=="NOT_RUN"
               and not r["watchdog_evidence"]["internal_otp_verified"] for r in reports)
    print(json.dumps(reports,indent=2,ensure_ascii=False))

if __name__=="__main__":
    main()
