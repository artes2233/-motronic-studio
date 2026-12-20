from pathlib import Path
import sys,hashlib
p=Path(sys.argv[1])
for name,expected in {'core58.original.inc':'9b187a44bfdc9a9ef85ead280b9c55b713756470071bd056a277cbcff9e7c963','bench_bounded.original.cpp':'41b4bf5e70aedc7a80c7266693822f60fa03e00e2921130ef09ee1e4ebd39ff5','bounded.inc':'2b2fb482575a224245f36ca0e64dece6e33f7c6baea024ecff8b2454bc010ac6','board.inc':'43dccd6ef6a438e6463002542cb2c17f35a0d325111331a8c3b0534151f07a9b'}.items():
    if hashlib.sha256((p/name).read_bytes()).hexdigest()!=expected:raise ValueError('source SHA mismatch: '+name)
core=(p/'core58.original.inc').read_text()
def one(s,a,b):
    assert s.count(a)==1,(a,s.count(a));return s.replace(a,b)
# Wrap only the existing access methods: no additional calls to SFR or memory reads.
core=one(core,'u8 any_r8(u16 a){','''void (*operand_observer)(u64,u16,u16,u8,u16,bool)=nullptr;
unsigned operand_depth=0;
u8 any_r8(u16 a){
 auto v=raw_r8(a); if(operand_observer && !operand_depth) operand_observer(cycles,PPC,a,1,v,false); return v;
}
u8 raw_r8(u16 a){''')
core=one(core,'u16 any_r16(u16 a){','''u16 any_r16(u16 a){
 ++operand_depth; auto v=raw_r16(a); --operand_depth;
 if(operand_observer && !operand_depth) operand_observer(cycles,PPC,a&0xfffe,2,v,false); return v;
} u16 raw_r16(u16 a){''')
core=one(core,'void any_w8(u16 a,u8 v){','''void any_w8(u16 a,u8 v){
 raw_w8(a,v); if(operand_observer && !operand_depth) operand_observer(cycles,PPC,a,1,v,true);
} void raw_w8(u16 a,u8 v){''')
core=one(core,'void any_w16(u16 a,u16 v){','''void any_w16(u16 a,u16 v){
 ++operand_depth; raw_w16(a,v); --operand_depth;
 if(operand_observer && !operand_depth) operand_observer(cycles,PPC,a&0xfffe,2,v,true);
} void raw_w16(u16 a,u16 v){''')
(p/'core58.inc').write_text(core)
bench=(p/'bench_bounded.original.cpp').read_text()
bench=one(bench,'static bounded::File adc_out,write_out;','''static bounded::File adc_out,write_out;
#include "operand_witness.inc"''')
bench=one(bench,'bounded::File summary(dir/"summary.txt");','''bounded::File summary(dir/"summary.txt");
 bounded::File witness(dir/"operands.csv");
 bounded::File prefix(dir/"operand_prefix.csv");
 witness_header(witness);witness_header(prefix);''')
bench=one(bench,'  step(c);++n;','  witness_step(c,n+1,witness,prefix);++n;')
bench=one(bench,'&adc_out,&write_out})','&adc_out,&write_out,&witness,&prefix})')
(p/'bench_bounded.cpp').write_text(bench)
