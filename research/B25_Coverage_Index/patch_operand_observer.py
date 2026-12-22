from pathlib import Path
def edit(fn,a,b):
 p=Path(fn);x=p.read_bytes();e=b'\r\n' in x;s=x.decode().replace('\r\n','\n');assert s.count(a)==1,(fn,a,s.count(a));s=s.replace(a,b)
 p.write_bytes(s.replace('\n','\r\n' if e else '\n').encode())
edit('engine.cpp','static void record(', 'static u64 gate=0,varied=0,first_addr=0,first_value=0,taken=0,other=0,zero=0,rx=0,nonzero=0;\nstatic void record(')
edit('engine.cpp','static void record(u64 t,u16 pc,u16 addr,u8 value){','static void record(u64 t,u16 pc,u16 addr,u8 value){\n if(pc==0x95CD){if(!gate){first_addr=addr;first_value=value;}++gate;if(addr!=first_addr||value!=first_value)++varied;}')
edit('engine.cpp',' u64 steps=0;', ''' c.observer=[](u64,u16,u16 a,u8 v,bool w){if(!w&&a==0x6041){++rx;if(v)++nonzero;}};
 u64 steps=0;''')
edit('engine.cpp','   cout<<"OFF "','''   cerr<<"M "<<gate<<" "<<varied<<" "<<first_addr<<" "<<first_value<<" "<<taken<<" "<<other<<" "<<zero<<" "<<rx<<" "<<nonzero<<'\\n';
   cout<<"OFF "''')
edit('engine.cpp','   step(c);c.board.advance(c.cycles);','''   step(c);c.board.advance(c.cycles);
   if(slot>=25&&rpm>=40000){
    if(c.PPC==0x95D2){if(c.PC==0x9637&&(c.mem[0x1c]&4))++taken;else ++other;}
    if(c.PPC==0x9637&&c.mem[0x44d6]==0&&c.mem[0x44d7]==0)++zero;
   }''')

p=Path('core58.inc');s=p.read_bytes();start=s.index(b'void mcs96_device::ldb_indexed_2b_full()');end=s.index(b'void mcs96_device::addcb_direct_2b_full()',start);e=b'\r\n' if b'\r\n' in s[start:end] else b'\n'
a=b'reg_w8(OP2, any_r8(OP1));';b=e.join((b'const u8 actual=any_r8(OP1);',b'\treg_w8(OP2,actual);',b'\tif(PPC==0x95CD && data_read)data_read(cycles,PPC,OP1,actual);'))
assert s[start:end].count(a)==1
p.write_bytes(s[:start]+s[start:end].replace(a,b)+s[end:])
