from pathlib import Path
import hashlib
import sys
import argparse

HERE=Path(__file__).resolve().parent
PINS={
  "bench_bounded.cpp":"d29d9f70bcf40afc8f8177a101070ee142f3c3e56192573996c998c83a3272bc",
  "core58.inc":"250272f0a31635f54887f01fc603cd69d5834e2417ac9e29ae9c46e6b820d1ea",
  "board.inc":"43dccd6ef6a438e6463002542cb2c17f35a0d325111331a8c3b0534151f07a9b",
  "bounded.inc":"2b2fb482575a224245f36ca0e64dece6e33f7c6baea024ecff8b2454bc010ac6",
}
def once(s,a,b):
 if s.count(a)!=1: raise ValueError("wrong source anchor: "+a)
 return s.replace(a,b,1)
def prepare(source,dest,include):
 data={k:(source/k).read_bytes() for k in PINS}
 assert all(hashlib.sha256(b).hexdigest()==PINS[k] for k,b in data.items())
 core=data['core58.inc'].decode()
 core=once(core,'void (*adc_observer)(u64,u16,u8,int,u16)=nullptr;','''void (*adc_observer)(u64,u16,u8,int,u16)=nullptr;
void (*map_qualification_read)(u64,u16,u16,u8)=nullptr;
void (*map_qualification_write)(u64,u16,u16,u8)=nullptr;
''')
 core=once(core,'return a==0?0:mem[a];} u16 any_r16','''if(map_qualification_read&&((a>=0xf20a&&a<0xf245)||a==0xf910||a==0xf911||a==0x823a||a==0x823b||a==0xea16||a==0xea17||a==0x44cc||a==0x44cd))map_qualification_read(cycles,PPC,a,mem[a]);
return a==0?0:mem[a];} u16 any_r16''')
 core=once(core,'mem[a]=v;if(adc_ram_watch(a))','''mem[a]=v;
if(map_qualification_write&&(a==0x44cc||a==0x44cd))map_qualification_write(cycles,PPC,a,v);
if(adc_ram_watch(a))''')
 bench=data['bench_bounded.cpp'].decode()
 bench=once(bench,'#include "bounded.inc"','#include "bounded.inc"\n#include "qual_gate.inc"')
 bench=once(bench,'if(argc!=6)throw runtime_error("ROM MASK SCENARIO OUT DURATION_MODEL_CYCLES");',
   'if(argc!=7)throw runtime_error("ROM MASK SCENARIO OUT DURATION_MODEL_CYCLES read_only|one_cell");\n string mode=argv[6]; if(mode!="read_only"&&mode!="one_cell")throw runtime_error("unsupported qualification mode");')
 bench=once(bench,'c.adc_lifecycle=life_record;', 'c.adc_lifecycle=life_record;\n qual::init(dir,rom,mode=="one_cell");\n c.map_qualification_read=qual::native_read;\n c.map_qualification_write=qual::native_write;')
 bench=once(bench,'  step(c);++n;', '  qual::before(c,rom,n);\n  step(c);++n;\n  qual::after(c,rom,p,t,n);')
 bench=once(bench,' row();\n if(!equal',' row();qual::done();\n if(!equal')
 data.update({"core58.inc":core.encode(),"bench_bounded.cpp":bench.encode(),
              "qual_gate.inc":include.read_bytes()})
 dest.mkdir(exist_ok=False)
 for n,b in data.items():
  with (dest/n).open("xb") as f:f.write(b)
if __name__=="__main__":
 p=argparse.ArgumentParser()
 p.add_argument("source",type=Path);p.add_argument("new_directory",type=Path)
 p.add_argument("--include",type=Path,default=HERE/"qual_gate.inc")
 a=p.parse_args();prepare(a.source,a.new_directory,a.include)

