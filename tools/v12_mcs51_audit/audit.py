"""Read-only MCS-51 bounded disassembly; no execution or I/O replies."""
import argparse
import hashlib
from pathlib import Path
import subprocess
import re

PINNED = {
    "eml": "b83c1ac95daab21272f8cfdf8b0133c75ec2471c72b9c47c90eff5a5ac1120d0",
    "m70": "e439262406b3764b6643ce2406c563f9edc75fe97098dbf89c9ada8309a0b2b1",
    "m40": "9a5a6983dbc9c73b471989e8a9e1f14b35801671b208c300799912d793e8e406",
    "mask": "7091b4dea15a6c35b52609a3ac5db0f4f8196629f0bd2cd388b112c7e2396e62",
}

def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()

def decode(tool, path, arch, pc, size):
    cmd = [tool, str(path), "-arch", arch, "-basepc", f"0x{pc:x}", "-skip", f"0x{pc:x}", "-count", f"0x{size:x}"]
    # Zero base pc is implicit; some releases reject explicit -basepc 0.
    if pc == 0:
        cmd = [tool, str(path), "-arch", arch, "-count", f"0x{size:x}"]
    out = subprocess.check_output(cmd, text=True)
    rows = {}
    for line in out.splitlines():
        match = re.fullmatch(r"([0-9a-fA-F]+):\s+((?:[0-9a-fA-F]{2}\s+)+)(.*)",line)
        if not match:
            raise ValueError(f"unparsed disassembler row: {line!r}")
        rows[int(match[1], 16)] = ("".join(match[2].split()).lower(), "".join(match[3].lower().split()))
    return rows

def check(tool, path, arch, pc, size, expected):
    found = decode(tool,path,arch,pc,size)
    if found != expected:
        raise AssertionError((arch,hex(pc),found,expected))
    return len(found)

def main():
    parser=argparse.ArgumentParser()
    parser.add_argument("--tool",default="unidasm")
    for key in PINNED:
        parser.add_argument("--"+key,required=True,type=Path)
    args=parser.parse_args()
    paths={key:getattr(args,key) for key in PINNED}
    for key,path in paths.items():
        assert digest(path)==PINNED[key],(key,"input hash")
        assert path.stat().st_size == (8192 if key=="mask" else 32768)
    checks=0
    # EML has its own code image at zero, no DME mask.
    for arch in ("i8051","i8052"):
        for v,tramp,handler in ((0,0x7f00,0x46f0),(3,0x7f03,0xe00),(0x13,0x7f06,0xaf0),
                                (0x1b,0x7f09,0xd44),(0x23,0x7f0f,0x7727),(0x2b,0x7f0c,0x5212)):
            for start,end in ((v,tramp),(tramp,handler)):
                checks+=check(args.tool,args.eml,arch,start,3,{start:(f"02{end:04x}",f"ljmp${end:04x}")})
        checks+=check(args.tool,args.eml,arch,0x46f0,8,{
            0x46f0:("7581c4","movsp,#$c4"),0x46f3:("90fd00","movdptr,#$fd00"),
            0x46f6:("e4","clra"),0x46f7:("f0","movx@dptr,a")})
    # Candidate DME layout: separate 8 KiB mask at zero, ROM offsets 0x2000..0x7fff
    # retain those CPU addresses. The mirror at 0x8000 is unused here.
    for arch in ("i8051","i8052","sab80c515"):
        checks+=check(args.tool,args.mask,arch,0,3,{0:("020073","ljmp$0073")})
    checks+=check(args.tool,args.mask,"sab80c515",0x73,11,{
        0x73:("e5a9","mova,ip0"),0x75:("a2e6","movc,acc.6"),
        0x77:("92d5","movf0,c"),0x79:("d2be","setbswdt"),0x7b:("0220e0","ljmp$20e0")})
    for key,base,stop in (("m70",0x6000,0x6153),("m40",0x5c00,0x5cea)):
        path=paths[key]
        checks+=check(args.tool,path,"sab80c515",0x20e0,3,{0x20e0:(f"02{base:04x}",f"ljmp${base:04x}")})
        for arch in ("i8051","i8052","sab80c515"):
            wd,clk=("swdt","clk") if arch=="sab80c515" else ("ip.6","$d8.6")
            checks+=check(args.tool,path,arch,base,13,{
                base:("d2be",f"setb{wd}"),base+2:("d2de",f"setb{clk}"),
                base+4:("7583a0","movdph,#$a0"),base+7:("758281","movdpl,#$81"),
                base+10:("7401","mova,#$01"),base+12:("f0","movx@dptr,a")})
            checks+=check(args.tool,path,arch,stop,1,{stop:("e2","movxa,@r0")})
    assert all(digest(path)==PINNED[key] for key,path in paths.items())
    print(f"PASS {checks} independently decoded instruction rows; exact input SHA unchanged; no execution, engine NOT_RUN")
    print("C515 candidate SWDT and CLKOUT observed earlier than first external write; exact silicon/board remains UNVERIFIED")
if __name__=="__main__":
    main()
