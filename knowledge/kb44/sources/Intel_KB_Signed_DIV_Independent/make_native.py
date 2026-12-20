from pathlib import Path
s=Path('../agent_idle_native/native.cpp').read_text()
s=s.replace(' ofstream dtc(dir/"dtc_read.csv");',''' ofstream dv(dir/"signed_div.csv");
 dv<<"cycle;pc;opcode;width;dividend;divisor;initial_psw;next;executed;actual_low;actual_high;actual_psw;mem4116;mem4118;mem411a;mem4472\\n";
 ofstream dtc(dir/"dtc_read.csv");''')
needle='   step(c);\n   if(ip)idle'
assert s.count(needle)==1
s=s.replace(needle,'''   unsigned op=c.mem[u16(pc+1)],a=op&3,at=u16(pc+2),wd=0,dst=0;
   int32_t num=0;int den=0;unsigned ps=c.PSW;auto now=c.cycles;
   if(c.mem[pc]==0xfe&&((op&0xfc)==0x8c||(op&0xfc)==0x9c)){
    wd=(op&0xf0)==0x80?16:8;
    auto get=[&](){return unsigned(c.mem[u16(at++)]);};
    unsigned source=get(),val=0,ea=0;
    if(a==0)val=wd==16?wid(source):c.mem[source];
    if(a==1){val=source;if(wd==16)val|=get()<<8;}
    if(a==2)ea=wid(source&0xfe);
    if(a==3){unsigned low=get();int off=int8_t(low);if(source&1)off=int16_t(low|(get()<<8));unsigned b=source&0xfe;ea=u16(off+(b?wid(b):0));}
    if(a>=2)val=wd==16?wid(ea):c.mem[ea];
    dst=get();if(wd==16)dst&=0xfc;
    num=wd==16?int32_t(wid(dst)|(wid(dst+2)<<16)):int16_t(wid(dst));den=wd==16?int16_t(val):int8_t(val);
   }
   step(c);
   if(wd){unsigned lo=wd==16?wid(dst):c.mem[dst],hi=wd==16?wid(dst+2):c.mem[dst+1];
   dv<<dec<<now<<';'<<hex<<pc<<';'<<op<<dec<<';'<<wd<<';'<<num<<';'<<den<<';'<<ps<<';'<<hex<<c.PC<<dec<<';'<<unsigned(c.PPC==pc)<<';'<<lo<<';'<<hi<<';'<<c.PSW<<';'<<wid(0x4116)<<';'<<wid(0x4118)<<';'<<wid(0x411a)<<';'<<wid(0x4472)<<'\\n';}
   if(ip)idle''')
Path('native.cpp').write_text(s)
