from pathlib import Path
import sys
src=Path(sys.argv[1]).read_text()
src=src.replace(' ofstream gate(dir/', ''' ofstream chain(dir/"chain.csv");
 chain<<"cycle,pc,next,ce,d0,d2,d3,cd,b6,ba,cc,tune,weight,rem,mode,r40,r1a,r1e,r48,r20,ce_after,d0_after,d2_after,d3_after,rem_after,r48_after,product_after,base68,base6e,psw_after,next_pc\\n";
 auto word=[&](unsigned a){return unsigned(c.mem[a])+(unsigned(c.mem[a+1])<<8);};
 ofstream gate(dir/''')
src=src.replace('   auto reset=c.resets;step(c);','''   bool watch=pc==0x8825||pc==0x8828||pc==0x883d||pc==0x8842||pc==0xe255||pc==0xe25a||pc==0xe28f||pc==0xe294||pc==0xe2e8||pc==0xbeab||pc==0xbeb9||pc==0xbec4||pc==0x9a40||pc==0x9a52||pc==0x9a55||pc==0x9a65;
   if(watch){chain<<dec<<c.cycles<<','<<hex<<pc<<dec; for(unsigned v:{word(0x44ce),word(0x44d0),unsigned(c.mem[0xd2]),unsigned(c.mem[0xd3]),unsigned(c.mem[0xcd]),unsigned(c.mem[0xb6]),unsigned(c.mem[0xba]),unsigned(c.mem[0xcc]),unsigned(c.mem[word(0x68)+0x61]),unsigned(c.mem[0x4662]),unsigned(c.mem[0x4661]),unsigned(c.mem[0x4490]),word(0x40),word(0x1a),word(0x1e),word(0x48),unsigned(c.mem[0x20])})chain<<','<<v;}
   auto reset=c.resets;step(c);
   if(watch){for(unsigned v:{word(0x44ce),word(0x44d0),unsigned(c.mem[0xd2]),unsigned(c.mem[0xd3]),unsigned(c.mem[0x4661]),word(0x48),word(0x1c)+(word(0x1e)<<16),word(0x68),word(0x6e),unsigned(c.PSW)})chain<<','<<v;chain<<','<<unsigned(c.PC)<<'\\n';}''')
src=src.replace('cycle,pc,next,ce','cycle,pc,ce')
Path(sys.argv[2]).write_text(src)
