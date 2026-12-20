#!/usr/bin/env python3
"""Deterministically materialize the exact stock core with passive process-observation hooks."""
import argparse,hashlib,io,zipfile
from pathlib import Path
DOT49="562c23131ea6e72b30d449ad5f70b9ac1956be9b29dee52c31da5fa7a4c9138b"
CORE="9b187a44bfdc9a9ef85ead280b9c55b713756470071bd056a277cbcff9e7c963"
BOARD="43dccd6ef6a438e6463002542cb2c17f35a0d325111331a8c3b0534151f07a9b"
FUEL="91215bb08a072ba1836dfb6ef206d93740f5859b61d9da72d2594f7fa765becc"
STEP="2b1c1ceaaa5eaa44bcde8ae13b481138ce9c2eabaffa8cc39340666efa32885d"
PREFIX="2b8a3db9e3339c1a85cd49ac5b6057bce3eac80b3a1aa60201700376ca65fc45"
STOP=7200003
HERE=Path(__file__).resolve().parent
def sha(x):return hashlib.sha256(x).hexdigest()
def need(x,why):
    if not x:raise ValueError(why)
def fixed(path,limit,pin=None):
    with Path(path).open("rb") as f:b=f.read(limit+1)
    need(len(b)<=limit and (pin is None or sha(b)==pin),"EXACT_INPUT:"+Path(path).name)
    return b
def member(z,k,n,pin):
    need(z.getinfo(k).file_size==n,"MEMBER_SIZE:"+k)
    b=z.read(k)
    need(len(b)==n and sha(b)==pin,"MEMBER_PIN:"+k)
    return b
def once(s,k,v):
    need(s.count(k)==1,"SOURCE_ANCHOR:"+k)
    return s.replace(k,v,1)
def derive_tape(fuel):
    # Reproduce only the v3-step generator's sensor data branch; do not use its external client.
    key=lambda line:int(line.split(b";",1)[0])
    orig=fixed(fuel,2*1024*1024,FUEL)
    source=[l for l in orig.splitlines() if key(l)<50_000_000 and not l.startswith(b"5200000;ADC;0;")]
    source.append(b"5200000;ADC;0;300")
    full=b"\n".join(sorted(source,key=key))+b"\n"
    need(len(full)==544296 and full.count(b"\n")==32432 and sha(full)==STEP,"V3_STEP_DERIVATION")
    prefix=b"".join(l for l in full.splitlines(keepends=True) if key(l)<STOP)
    need(len(prefix)==73195 and prefix.count(b"\n")==4613 and sha(prefix)==PREFIX,"EXACT_PREFIX")
    return prefix
def source(dot49,fuel,dst):
    with zipfile.ZipFile(io.BytesIO(fixed(dot49,4*1024*1024,DOT49))) as z:
        orig=member(z,"coord47/candidate/core58.inc",108298,CORE)
        board=member(z,"coord47/deps/board.inc",1666,BOARD)
    s=once(orig.decode(),"void (*adc_observer)(u64,u16,u8,int,u16)=nullptr;",
        """void (*adc_observer)(u64,u16,u8,int,u16)=nullptr;
// Host-only observers. Exact guest ROM, mask, branch, state and access results are unchanged.
void (*f425_byte_observer)(u64,u16,u16,u16,u8,u8,bool)=nullptr;
void (*f425_opcode_observer)(u64,u16)=nullptr;""")
    s=once(s,"u8 any_r8(u16 a){","u8 any_r8(u16 a){const u16 requested=a;")
    s=once(s,"return a==0?0:mem[a];} u16 any_r16",
        """const u8 raw=a==0?0:mem[a];
if(f425_byte_observer)f425_byte_observer(cycles,PPC,requested,a,raw,raw,false);
return raw;} u16 any_r16""")
    s=once(s,"void any_w8(u16 a,u8 v){","void any_w8(u16 a,u8 v){const u16 requested=a;")
    s=once(s,"if(a && (a<0x2000 || (a>=0x4000 && a<0x8000))) mem[a]=v;",
        """if(a && (a<0x2000 || (a>=0x4000 && a<0x8000))){
const u8 old=mem[a];mem[a]=v;
if(f425_byte_observer)f425_byte_observer(cycles,PPC,requested,a,old,v,true);
}""")
    anchor="\tPPC = PC;\n\tif(debugger_enabled())"
    need(s.count(anchor)==2,"FETCH_AND_FETCH_NOIRQ_HOOK")
    s=s.replace(anchor,"\tPPC = PC;\n\tif(f425_opcode_observer)f425_opcode_observer(cycles,PPC);\n\tif(debugger_enabled())")
    files={"core58.inc":s.encode(),"board.inc":board,"input_tape.csv":derive_tape(fuel),
           "f425_readonly.cpp":(HERE/"f425_readonly.cpp").read_bytes()}
    dst.mkdir(exist_ok=False)
    for n,b in files.items():
        with (dst/n).open("xb") as f:f.write(b)
    return {n:sha(b) for n,b in sorted(files.items())}
if __name__=="__main__":
    p=argparse.ArgumentParser()
    for k in ("dot49","fuel","out"):p.add_argument(k,type=Path)
    a=p.parse_args()
    for n,h in source(a.dot49,a.fuel,a.out).items():print(h,n)
