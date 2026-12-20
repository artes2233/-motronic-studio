from pathlib import Path
s=Path('../coord51/main.cpp').read_text()
s=s.replace(' ofstream dtc(dir/"dtc_read.csv");',''' ofstream idle(dir/"idle_upstream.csv");
 idle<<"cycle;pc;r1c;r20;r49;b6;cd;d2;ram44ef;ram44f0;ram46d0;ram46d1;next;ram44f0_after;ram46d0_after;ram46d1_after\\n";
 ofstream dtc(dir/"dtc_read.csv");''')
s=s.replace('   step(c);\n   if(dprobe)','''   auto wid=[&](unsigned a){return unsigned(c.mem[a])+256u*c.mem[(a+1)&65535];};
   bool ip=pc==0xb86f||pc==0xb880||pc==0xcffc||pc==0xd00d||pc==0xd007||pc==0xd018||pc==0xcd8f||pc==0xce63||pc==0xcef6||pc==0xcfbd||pc==0xcfde;
   if(ip)idle<<dec<<c.cycles<<';'<<hex<<pc<<dec<<';'<<wid(0x1c)<<';'<<wid(0x20)<<';'<<unsigned(c.mem[0x49])<<';'<<unsigned(c.mem[0xb6])<<';'<<unsigned(c.mem[0xcd])<<';'<<unsigned(c.mem[0xd2])<<';'<<unsigned(c.mem[0x44ef])<<';'<<wid(0x44f0)<<';'<<unsigned(c.mem[0x46d0])<<';'<<unsigned(c.mem[0x46d1]);
   step(c);
   if(ip)idle<<';'<<hex<<c.PC<<dec<<';'<<wid(0x44f0)<<';'<<unsigned(c.mem[0x46d0])<<';'<<unsigned(c.mem[0x46d1])<<'\\n';
   if(dprobe)''')
Path('native.cpp').write_text(s)
