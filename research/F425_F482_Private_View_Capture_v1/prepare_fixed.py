#!/usr/bin/env python3
"""Build a bounded host-only view from the exact frozen M13 passive observer/kernel."""
import argparse,hashlib,io,zipfile
from pathlib import Path
HERE=Path(__file__).resolve().parent
M13="6b1b1c52b4f4ff4923dece89e518f2ff6631002d2f062b4f8d9e61a211a1f093"
M13_REC="ae38674509fc4cb9c7be452c30581d184afb1bea04d4e8958d95a62be112b34b"
M13_CPP="feeb63fa1057e53af0daedcad5ccb61a4f4c845abe901169d99ef3ac4ad1b000"
DOT49="562c23131ea6e72b30d449ad5f70b9ac1956be9b29dee52c31da5fa7a4c9138b"
CORE="9b187a44bfdc9a9ef85ead280b9c55b713756470071bd056a277cbcff9e7c963"
BOARD="43dccd6ef6a438e6463002542cb2c17f35a0d325111331a8c3b0534151f07a9b"
FUEL="91215bb08a072ba1836dfb6ef206d93740f5859b61d9da72d2594f7fa765becc"
STEP="2b1c1ceaaa5eaa44bcde8ae13b481138ce9c2eabaffa8cc39340666efa32885d"
PREFIX="2b8a3db9e3339c1a85cd49ac5b6057bce3eac80b3a1aa60201700376ca65fc45"
STOP=7200003
def need(ok,err):
    if not ok:raise ValueError(err)
def sha(b):return hashlib.sha256(b).hexdigest()
def sealed(p,cap,pin):
    with Path(p).open("rb") as f:b=f.read(cap+1)
    need(len(b)<=cap and sha(b)==pin,"EXACT_INPUT:"+Path(p).name)
    return b
def member(z,name,cap,pin):
    i=z.getinfo(name);need(i.file_size<=cap,"BASE_MEMBER_BOUND:"+name)
    b=z.read(i);need(sha(b)==pin,"BASE_MEMBER_SHA:"+name);return b
def once(s,a,b):
    need(s.count(a)==1,"EXACT_SOURCE_ANCHOR:"+a)
    return s.replace(a,b,1)
def derive_tape(fuel):
    key=lambda l:int(l.split(b";",1)[0])
    body=[l for l in sealed(fuel,2*1024*1024,FUEL).splitlines() if key(l)<50000000 and not l.startswith(b"5200000;ADC;0;")]
    body.append(b"5200000;ADC;0;300")
    full=b"\n".join(sorted(body,key=key))+b"\n"
    need((len(full),full.count(b"\n"),sha(full))==(544296,32432,STEP),"EXACT_STIMULUS_REGENERATION")
    tape=b"".join(x for x in full.splitlines(keepends=True) if key(x)<STOP)
    need((len(tape),tape.count(b"\n"),sha(tape))==(73195,4613,PREFIX),"EXACT_DOT_PREFIX")
    return tape
def core_passive(s):
    s=once(s,"void (*adc_observer)(u64,u16,u8,int,u16)=nullptr;",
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
    target="\tPPC = PC;\n\tif(debugger_enabled())"
    need(s.count(target)==2,"BOTH_FETCH_BRANCHES")
    s=s.replace(target,"\tPPC = PC;\n\tif(f425_opcode_observer)f425_opcode_observer(cycles,PPC);\n\tif(debugger_enabled())")
    need(sha(s.encode())=="6f589f8846e91340fa91739abc24626b806e6a58febf591f7a85b33754917e76","M13_CORE_EXACT")
    return s
def core_view(s):
    s=once(s,"void (*f425_opcode_observer)(u64,u16)=nullptr;",
           """void (*f425_opcode_observer)(u64,u16)=nullptr;
// Set only by the fixed private host experiment, not by guest software.
u8 (*f482_private_view)(u64,u16,u16,u16,u8)=nullptr;""")
    return once(s,"""const u8 raw=a==0?0:mem[a];
if(f425_byte_observer)f425_byte_observer(cycles,PPC,requested,a,raw,raw,false);
return raw;} u16 any_r16""",
    """const u8 raw=a==0?0:mem[a];
const u8 effective=f482_private_view?f482_private_view(cycles,PPC,requested,a,raw):raw;
if(f425_byte_observer)f425_byte_observer(cycles,PPC,requested,a,raw,effective,false);
return effective;} u16 any_r16""")
def observer_view(s):
    s=once(s,"static void fetch(u64 tick,u16 pc){",'#include "f482_recipe.inc"\nstatic void fetch(u64 tick,u16 pc){')
    s=once(s," if(active){need(!in_opcode", " if(active||ad_watch||ad_extra){need(!in_opcode")
    s=once(s,''' if(!active)return;
 if(in_opcode)need(ppc==fetched_pc,"data access / fetched opcode mismatch");''',
       ''' if(!active&&!ad_watch)return;
 if(in_opcode)need(ppc==fetched_pc,"data access / fetched opcode mismatch");''')
    s=once(s," const auto pc=in_opcode?fetched_pc:ppc;\n bus->line()",
        """ const auto pc=in_opcode?fetched_pc:ppc;
 if(in_opcode){
  route_read(pc,want,got,prior,write);
  ad_access(tick,pc,got,prior,value,write);
 }
 if(!active)return;
 bus->line()""")
    s=once(s,' else if(e.kind=="ADC"){c.analog[e.id]=e.raw;++adc_tot;}',
      ''' else if(e.kind=="ADC"){
  c.analog[e.id]=e.raw;++adc_tot;
  if(e.tick==5200000&&e.id==0&&e.raw==300)guard_input=true;
 }''')
    s=once(s,"tick>=7000000&&s[D2]==38&&s[AD]==61&&s[AF]==61",
      "tick>=7000000&&s[D2]==38&&(treatment||(s[AD]==61&&s[AF]==61))")
    s=once(s,' need(argc==5,"ROM MASK EXACT_SENSOR_TAPE NEW_OUTPUT");',
      ''' need(argc==6,"ROM MASK EXACT_SENSOR_TAPE NEW_OUTPUT FIXED_STOCK_OR_F482");
 const string variant(argv[5]);
 need(variant=="stock"||variant=="f482","fixed mode must be stock or f482");
 treatment=variant=="f482";''')
    s=once(s," ops=&pc;bus=&mem;wins=&windows;feedlog=&applied;",
      ''' File ve(out/"view_events.csv","seq;action;tick;step;pc;cpu_addr;before_raw;after_raw",2);
 File vr(out/"view_reads.csv","seq;native_seq;case_id;step;tick;pc;requested_addr;cpu_addr;stock_raw;effective_raw;mode",1);
 File ad(out/"ad_chain.csv","seq;step;tick;pc;cpu_addr;kind;old_raw;value_raw",3000);
 File ast(out/"ad_compare_steps.csv","seq;step;tick_before;tick_after;requested_pc;exec_pc;next_pc;ad_before;af_before;psw_before;ad_after;af_after;psw_after",4);
 ops=&pc;bus=&mem;wins=&windows;feedlog=&applied;view_events=&ve;view_reads=&vr;ad_chain=&ad;ad_steps=&ast;''')
    s=once(s," c.f425_byte_observer=observe;c.f425_opcode_observer=fetch;",
             " c.f425_byte_observer=observe;c.f425_opcode_observer=fetch;c.f482_private_view=lifetime_view;")
    s=once(s,"  if(active||requested==0xa2c5)before=peek(c);",
             "  if(active||requested==0xa2c5||ad_watch||ad_extra)before=peek(c);")
    s=once(s,'''  in_opcode=false;fetch_tick=0;fetched_pc=0;
  step(c);
  if(active){''',
      '''  view_context(before,requested,tick);
  const auto pre_flags=c.PSW;
  in_opcode=false;fetch_tick=0;fetched_pc=0;
  step(c);
  view_end(c.cycles,c.PPC,c.PC);
  start_primary_route(before,requested,tick,c.PPC,c.PC);
  finish_ad_step(before,c,requested,tick,pre_flags);
  if(active){''')
    s=once(s," pc.close();mem.close();windows.close();applied.close();",
      ''' need(hits==1&&!view_live&&view_removed==treatment,"expected read view lifecycle and no open scope");
 need(ve.rows==(treatment?2u:0u)&&vr.rows==1,"exact fixed view event cardinality");
 pc.close();mem.close();windows.close();applied.close();ve.close();vr.close();ad.close();ast.close();''')
    return s
def build_sources(m13,dot49,fuel,dst):
    with zipfile.ZipFile(io.BytesIO(sealed(m13,1024*1024,M13))) as z:
        source=member(z,"f425_readonly.cpp",20000,M13_CPP)
        member(z,"receipt.json",8192,M13_REC)
        tape=member(z,"input_tape.csv",73195,PREFIX)
    need(tape==derive_tape(fuel),"M13_TAPE_EQUAL_WITH_INDEPENDENT_SOURCE")
    with zipfile.ZipFile(io.BytesIO(sealed(dot49,4*1024*1024,DOT49))) as z:
        core=member(z,"coord47/candidate/core58.inc",108298,CORE)
        board=member(z,"coord47/deps/board.inc",1666,BOARD)
    files={"core58.inc":core_view(core_passive(core.decode())).encode(),"board.inc":board,
           "f482_model.cpp":observer_view(source.decode()).encode(),"f482_recipe.inc":(HERE/"f482_recipe.inc").read_bytes(),
           "input_tape.csv":tape}
    dst.mkdir(exist_ok=False)
    for n,b in files.items():
        with (dst/n).open("xb") as f:f.write(b)
    return {n:sha(b) for n,b in sorted(files.items())}
if __name__=="__main__":
    p=argparse.ArgumentParser()
    for k in ("m13","dot49","fuel","out"):p.add_argument(k,type=Path)
    a=p.parse_args()
    for n,h in build_sources(a.m13,a.dot49,a.fuel,a.out).items():print(h,n)
