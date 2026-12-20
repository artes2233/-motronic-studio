from pathlib import Path
s=Path('../coord51/main.cpp').read_text()
s=s.replace('if(pc==0x2fae){','if(pc==0x2fae&&!std::getenv("NO_CLIENT")){')
s=s.replace(' ofstream dtc(dir/"dtc_read.csv");',''' ofstream idle(dir/"idle_reach.csv");
 idle<<"cycle;pc;b6;b7;be;r27;d4;cd;d2;ram44ec;ram44de;ram44ea;ram44ef;ram44f0;ram46d0;ram46d1;r1c;next;ram44f0_after;ram46d1_after\\n";
 ofstream dtc(dir/"dtc_read.csv");''')
s=s.replace('   step(c);\n   if(dprobe)','''   auto wid=[&](unsigned a){return unsigned(c.mem[a])+256u*c.mem[(a+1)&65535];};
   bool ip=pc==0xcd87||pc==0xcd8a||pc==0xcd8f||pc==0xce0d||pc==0xce10||pc==0xce13||pc==0xce16||pc==0xce1b||pc==0xce26||pc==0xce53||pc==0xce63||pc==0xce9d||pc==0xceb1||pc==0xcef6||pc==0xcf19||pc==0xcf29||pc==0xcf31||pc==0xd007||pc==0xd018||pc==0xcfbd||pc==0xcfde;
   if(ip)idle<<dec<<c.cycles<<';'<<hex<<pc<<dec<<';'<<unsigned(c.mem[0xb6])<<';'<<unsigned(c.mem[0xb7])<<';'<<unsigned(c.mem[0xbe])<<';'<<unsigned(c.mem[0x27])<<';'<<unsigned(c.mem[0xd4])<<';'<<unsigned(c.mem[0xcd])<<';'<<unsigned(c.mem[0xd2])<<';'<<wid(0x44ec)<<';'<<wid(0x44de)<<';'<<wid(0x44ea)<<';'<<unsigned(c.mem[0x44ef])<<';'<<wid(0x44f0)<<';'<<unsigned(c.mem[0x46d0])<<';'<<unsigned(c.mem[0x46d1])<<';'<<wid(0x1c);
   step(c);
   if(ip)idle<<';'<<hex<<c.PC<<dec<<';'<<wid(0x44f0)<<';'<<unsigned(c.mem[0x46d1])<<'\\n';
   if(dprobe)''')
Path('native.cpp').write_text(s)
