#!/usr/bin/env python3
"""Derive a narrow read observer from the accepted bounded stock VM source."""
from pathlib import Path
import argparse, hashlib
PINS = {
  "bench_bounded.cpp":"d29d9f70bcf40afc8f8177a101070ee142f3c3e56192573996c998c83a3272bc",
  "core58.inc":"250272f0a31635f54887f01fc603cd69d5834e2417ac9e29ae9c46e6b820d1ea",
  "board.inc":"43dccd6ef6a438e6463002542cb2c17f35a0d325111331a8c3b0534151f07a9b",
  "bounded.inc":"2b2fb482575a224245f36ca0e64dece6e33f7c6baea024ecff8b2454bc010ac6",
}
def once(s,a,b):
    if s.count(a)!=1: raise ValueError("anchor missing or ambiguous: "+a)
    return s.replace(a,b,1)
def build(src,dst,inc,anchor):
    data = {k:(src/k).read_bytes() for k in PINS}
    if any(hashlib.sha256(b).hexdigest()!=PINS[k] for k,b in data.items()):
        raise ValueError("accepted bounded sources differ from pins")
    core = once(data["core58.inc"].decode(),"void (*adc_observer)(u64,u16,u8,int,u16)=nullptr;",
        """void (*adc_observer)(u64,u16,u8,int,u16)=nullptr;
// Host private data-read view of a single fixed cell; no guest or image writes.
bool private_f8ca_read_view=false;
void (*f8c4_observe)(u64,u16,u16,u8,u8,bool)=nullptr;""")
    core = once(core,"return a==0?0:mem[a];} u16 any_r16",
        """const u8 stock=a==0?0:mem[a];
const u8 observed=private_f8ca_read_view&&a==0xf8ca?38:stock;
if(f8c4_observe&&((a>=0xf8c4&&a<=0xf8cd)||a==0xf994||a==0xf995||a==0x82ca||a==0x82cb||
  a==0xc9||((a>=0x48&&a<=0x5b)&&(PPC==0x935e||(PPC>=0xbcf7&&PPC<=0xbd28)))||
  (a>=0x4526&&a<=0x4529)))
 f8c4_observe(cycles,PPC,a,stock,observed,false);
return observed;} u16 any_r16""")
    core = once(core,"mem[a]=v;if(adc_ram_watch(a))",
        """mem[a]=v;
if(f8c4_observe&&((a>=0x4526&&a<=0x4529)||(PPC==0x935e&&(a==0x54||a==0x55))||
  (PPC==0xbcf7&&a==0x54))) f8c4_observe(cycles,PPC,a,v,v,true);
if(adc_ram_watch(a))""")
    bench=once(data["bench_bounded.cpp"].decode(),'#include "bounded.inc"',
               '#include "bounded.inc"\n#include "f8ca_proof.inc"')
    bench=once(bench,'if(argc!=6)throw runtime_error("ROM MASK SCENARIO OUT DURATION_MODEL_CYCLES");',
        """if(argc!=7)throw runtime_error("ROM MASK SCENARIO OUT LIMITED_TICKS stock|fixed_view");
 string mode=argv[6]; if(mode!="stock"&&mode!="fixed_view")throw runtime_error("unknown proof mode");""")
    bench=once(bench,'c.adc_lifecycle=life_record;',
        """c.adc_lifecycle=life_record;
 f8ca::open(dir,rom,mode=="fixed_view");
 c.f8c4_observe=f8ca::access;""")
    bench=once(bench,'  step(c);++n;',
        """  f8ca::before(c,rom,n);
  step(c);++n;
  f8ca::after(c,rom,p,t,n-1);""")
    bench=once(bench,' row();\n if(!equal',' row();f8ca::close(c,rom);\n if(!equal(mask.begin(),mask.end(),c.mem.begin()+8192))throw runtime_error(\"stock mask bytes changed\");\n if(!equal')
    data.update({"core58.inc":core.encode(),"bench_bounded.cpp":bench.encode(),
                 "f8ca_proof.inc":inc.read_bytes(),"anchor.inc":anchor.read_bytes()})
    dst.mkdir(exist_ok=False)
    for n,b in data.items():
        with (dst/n).open("xb") as f:f.write(b)
if __name__=="__main__":
    p=argparse.ArgumentParser()
    for k in ("src","dst","include","anchor"):p.add_argument(k,type=Path)
    a=p.parse_args();build(a.src,a.dst,a.include,a.anchor)
