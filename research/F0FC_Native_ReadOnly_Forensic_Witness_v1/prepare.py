#!/usr/bin/env python3
"""Extract only pinned DOT49 stock core/board and unchanged sensor prefix; no UART harness."""
import argparse,hashlib,io,zipfile
from pathlib import Path
DOT49="562c23131ea6e72b30d449ad5f70b9ac1956be9b29dee52c31da5fa7a4c9138b"
LOAD="6283db270e4d1bc3f7d6a470d23e8cfca16489ab9f8783248e656fbf8deaa63f"
CORE="9b187a44bfdc9a9ef85ead280b9c55b713756470071bd056a277cbcff9e7c963"
BOARD="43dccd6ef6a438e6463002542cb2c17f35a0d325111331a8c3b0534151f07a9b"
TAPE="32eb094f500efc0c1cd7f1e944a361aaa2c316880e75f34000e6a4262e09b5c7"
PREFIX="123026ecaaa6bff96d43cfa69b79e006817145132af8cc5e9d472e149414004d"
STOP=18470019
HERE=Path(__file__).resolve().parent
def sha(x):return hashlib.sha256(x).hexdigest()
def need(x,why):
    if not x:raise ValueError(why)
def fixed(path,limit,pin):
    with Path(path).open("rb") as f:b=f.read(limit+1)
    need(len(b)<=limit and sha(b)==pin,"EXACT_INPUT:"+Path(path).name)
    return b
def pinned(z,k,n,pin):
    need(z.getinfo(k).file_size==n,"MEMBER_SIZE:"+k)
    b=z.read(k);need(len(b)==n and sha(b)==pin,"MEMBER_PIN:"+k)
    return b
def once(s,k,v):
    need(s.count(k)==1,"SOURCE_ANCHOR:"+k)
    return s.replace(k,v,1)
def source(dot49,dst):
    with zipfile.ZipFile(io.BytesIO(fixed(dot49,4*1024*1024,DOT49))) as z:
        orig=pinned(z,"coord47/candidate/core58.inc",108298,CORE)
        board=pinned(z,"coord47/deps/board.inc",1666,BOARD)
        plan=pinned(z,"coord49/scenario.csv",900093,TAPE)
    # An exact prefix, not a hand-seeded/edited RF state. Old tester/client code is never extracted.
    tape=b"".join(l for l in plan.splitlines(keepends=True) if int(l.split(b";",1)[0])<STOP)
    need(sha(tape)==PREFIX and tape.count(b"\n")==6014,"EXACT_SENSOR_PREFIX")
    s=once(orig.decode(),"void (*adc_observer)(u64,u16,u8,int,u16)=nullptr;",
       """void (*adc_observer)(u64,u16,u8,int,u16)=nullptr;
// Passive host-only byte observer. No value substitution and no extra memory accesses.
void (*f0fc_observer)(u64,u16,u16,u16,u8,u8,bool)=nullptr;""")
    s=once(s,"u8 any_r8(u16 a){","u8 any_r8(u16 a){const u16 requested=a;")
    s=once(s,"return a==0?0:mem[a];} u16 any_r16",
       """const u8 raw=a==0?0:mem[a];
if(f0fc_observer)f0fc_observer(cycles,PPC,requested,a,raw,raw,false);
return raw;} u16 any_r16""")
    s=once(s,"void any_w8(u16 a,u8 v){","void any_w8(u16 a,u8 v){const u16 requested=a;")
    s=once(s,"if(a && (a<0x2000 || (a>=0x4000 && a<0x8000))) mem[a]=v;",
       """if(a && (a<0x2000 || (a>=0x4000 && a<0x8000))){
const u8 old=mem[a];mem[a]=v;
if(f0fc_observer)f0fc_observer(cycles,PPC,requested,a,old,v,true);
}""")
    out={"core58.inc":s.encode(),"board.inc":board,"input_tape.csv":tape,
         "f0fc_readonly.cpp":(HERE/"f0fc_readonly.cpp").read_bytes()}
    dst.mkdir(exist_ok=False)
    for n,b in out.items():
        with (dst/n).open("xb") as f:f.write(b)
    return {n:sha(b) for n,b in sorted(out.items())}
if __name__=="__main__":
    p=argparse.ArgumentParser();p.add_argument("dot49",type=Path);p.add_argument("out",type=Path)
    a=p.parse_args()
    for n,h in source(a.dot49,a.out).items():print(h,n)
