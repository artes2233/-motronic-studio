from pathlib import Path
s=Path('../coord51/main.cpp').read_text()
s=s.replace(' ofstream dtc(dir/"dtc_read.csv");',''' ofstream basef(dir/"base_scale.csv");
 basef<<"cycle;pc;x;e;b6;cd;d2;f;c3;c7;idx;y;delay;p;r25;r68;r6a;r6c;r26;r48;stored;sum_start;history_sum;next;xout;eout;delay_out;stored_out;word44d4;byte464a\\n";
 ofstream dtc(dir/"dtc_read.csv");''')
s=s.replace('   step(c);\n   if(dprobe)','''   const auto wbs=[&](unsigned a){return unsigned(c.mem[a])+256u*c.mem[(a+1)&65535];};
   const bool bp=pc==0x9a65||pc==0x9ae0||pc==0x9b06||pc==0x9b9a||pc==0x9b9f;
   if(bp){
    const unsigned start=(0x4121+unsigned(c.mem[0x4625])+((c.mem[0xb6]&1)?256u*c.mem[0x25]:0))&65535;
    unsigned sum=0;for(unsigned j=0;j<6;j++)sum+=c.mem[(start+j)&65535];
    basef<<dec<<c.cycles<<';'<<hex<<pc<<dec<<';'<<wbs(0x1e)<<';'<<unsigned(c.mem[0x20])<<';'<<unsigned(c.mem[0xb6])<<';'<<unsigned(c.mem[0xcd])<<';'<<unsigned(c.mem[0xd2])<<';'<<unsigned(c.mem[0x400f])<<';'<<unsigned(c.mem[0xc3])<<';'<<unsigned(c.mem[0xc7])<<';'<<unsigned(c.mem[0x4625])<<';'<<unsigned(c.mem[0x463a])<<';'<<unsigned(c.mem[0x46d4])<<';'<<unsigned(c.mem[0x4304])<<';'<<unsigned(c.mem[0x25])<<';'<<wbs(0x68)<<';'<<wbs(0x6a)<<';'<<wbs(0x6c)<<';'<<wbs(0x26)<<';'<<wbs(0x48)<<';'<<wbs(0x455e)<<';'<<start<<';'<<sum;
   }
   step(c);
   if(bp)basef<<';'<<hex<<c.PC<<dec<<';'<<wbs(0x1e)<<';'<<unsigned(c.mem[0x20])<<';'<<unsigned(c.mem[0x46d4])<<';'<<wbs(0x455e)<<';'<<wbs(0x44d4)<<';'<<unsigned(c.mem[0x464a])<<'\\n';
   if(dprobe)''')
Path('native.cpp').write_text(s)
