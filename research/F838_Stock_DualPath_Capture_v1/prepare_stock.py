#!/usr/bin/env python3
"""Select only exact stock interpreter sources and the DOT51 sensor prefix."""
import argparse,hashlib,io,zipfile
from pathlib import Path
HERE=Path(__file__).resolve().parent
DOT49="562c23131ea6e72b30d449ad5f70b9ac1956be9b29dee52c31da5fa7a4c9138b"
DOT51="8683c731ddb2bdc6288a9c9b57294fccc9383a5323c783596ce69661cd291fe3"
CORE="9b187a44bfdc9a9ef85ead280b9c55b713756470071bd056a277cbcff9e7c963"
CORE_OBS="6f589f8846e91340fa91739abc24626b806e6a58febf591f7a85b33754917e76"
BOARD="43dccd6ef6a438e6463002542cb2c17f35a0d325111331a8c3b0534151f07a9b"
TAPE_FULL="b90a5dc1cd9d51ebc4bd0c405184242366ac2c598625d1b10601ac982d072d89"
TAPE="71b61fbb9275a86bc9c30ae42dc0ec4d26fe168e5774a0e315a2f907710f35a5"
STOP=1800019
def need(x,why):
    if not x:raise ValueError(why)
def sha(b):return hashlib.sha256(b).hexdigest()
def load(p,cap,pin):
    with Path(p).open("rb") as f:b=f.read(cap+1)
    need(len(b)<=cap and sha(b)==pin,"PINNED_SOURCE:"+Path(p).name);return b
def member(z,n,k,pin):
    need(z.getinfo(n).file_size==k,"EXACT_SOURCE_MEMBER_SIZE:"+n)
    b=z.read(n);need(sha(b)==pin,"EXACT_SOURCE_MEMBER_SHA:"+n);return b
def once(s,a,b):
    need(s.count(a)==1,"EXACT_PASSIVE_SOURCE_ANCHOR:"+a);return s.replace(a,b,1)
def stock_sources(dot49,dot51,out):
    with zipfile.ZipFile(io.BytesIO(load(dot49,4*1024*1024,DOT49))) as z:
        core=member(z,"coord47/candidate/core58.inc",108298,CORE).decode("ascii")
        board=member(z,"coord47/deps/board.inc",1666,BOARD)
    with zipfile.ZipFile(io.BytesIO(load(dot51,16*1024*1024,DOT51))) as z:
        full=member(z,"coord51/scenario_final.csv",900093,TAPE_FULL)
    tape=b"".join(x for x in full.splitlines(keepends=True) if int(x.split(b";",1)[0])<STOP)
    need((len(tape),tape.count(b"\n"),sha(tape))==(9100,594,TAPE),"EXACT_DOT51_SENSOR_PREFIX")
    s=once(core,"void (*adc_observer)(u64,u16,u8,int,u16)=nullptr;",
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
    a="\tPPC = PC;\n\tif(debugger_enabled())"
    need(s.count(a)==2,"BOTH_FETCH_BRANCHES_PRESENT")
    s=s.replace(a,"\tPPC = PC;\n\tif(f425_opcode_observer)f425_opcode_observer(cycles,PPC);\n\tif(debugger_enabled())")
    need(sha(s.encode("ascii"))==CORE_OBS,"EXACT_M13_PASSIVE_CORE")
    out.mkdir(exist_ok=False)
    f={"core58.inc":s.encode("ascii"),"board.inc":board,"input_tape.csv":tape,
       "f838_stock.cpp":(HERE/"f838_stock.cpp").read_bytes()}
    for n,b in f.items():
        with (out/n).open("xb") as fd:fd.write(b)
    return {n:sha(b) for n,b in sorted(f.items())}
if __name__=="__main__":
    p=argparse.ArgumentParser()
    for n in ("dot49","dot51","out"):p.add_argument(n,type=Path)
    a=p.parse_args()
    for n,h in stock_sources(a.dot49,a.dot51,a.out).items():print(h,n)
