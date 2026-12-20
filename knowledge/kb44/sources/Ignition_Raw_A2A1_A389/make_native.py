from pathlib import Path
s=Path('../coord51/main.cpp').read_text()
s=s.replace(' ofstream dtc(dir/"dtc_read.csv");',''' ofstream ign(dir/"ignition.csv");
 ign<<"cycle;pc;r20;r1a;r49;b6;b7;c5;bb;c7;cd;d2;rad;rae;raf;ram445e;r3a;r3c;next;r20_after;rad_after;rae_after;raf_after;ram445e_after;r3a_after;r3c_after\\n";
 ofstream dtc(dir/"dtc_read.csv");''')
s=s.replace('   step(c);\n   if(dprobe)','''   auto wi=[&](unsigned a){return unsigned(c.mem[a])+256u*c.mem[(a+1)&65535];};
   bool ip=pc==0xa2a1||pc==0xa3dd||pc==0xa314||pc==0xa323||pc==0xa383||pc==0xa386||pc==0xa3cc||pc==0xa3cf||pc==0xd32f||pc==0xe657||pc==0xe745||pc==0xe747;
   if(ip)ign<<dec<<c.cycles<<';'<<hex<<pc<<dec<<';'<<wi(0x20)<<';'<<wi(0x1a)<<';'<<unsigned(c.mem[0x49])<<';'<<unsigned(c.mem[0xb6])<<';'<<unsigned(c.mem[0xb7])<<';'<<unsigned(c.mem[0xc5])<<';'<<unsigned(c.mem[0xbb])<<';'<<unsigned(c.mem[0xc7])<<';'<<unsigned(c.mem[0xcd])<<';'<<unsigned(c.mem[0xd2])<<';'<<unsigned(c.mem[0xad])<<';'<<unsigned(c.mem[0xae])<<';'<<unsigned(c.mem[0xaf])<<';'<<wi(0x445e)<<';'<<wi(0x3a)<<';'<<wi(0x3c);
   step(c);
   if(ip)ign<<';'<<hex<<c.PC<<dec<<';'<<wi(0x20)<<';'<<unsigned(c.mem[0xad])<<';'<<unsigned(c.mem[0xae])<<';'<<unsigned(c.mem[0xaf])<<';'<<wi(0x445e)<<';'<<wi(0x3a)<<';'<<wi(0x3c)<<'\\n';
   if(dprobe)''')
Path('native.cpp').write_text(s)
