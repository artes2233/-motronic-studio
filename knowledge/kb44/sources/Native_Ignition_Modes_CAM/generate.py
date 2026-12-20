from pathlib import Path as P
src=P('../coord47/candidate/core58.inc').read_text()
src=src.replace('void commit(u16 t){','''void (*cam_observer)(char,u64,u16,u8,u16,u16,unsigned,u16)=nullptr;
void commit(u16 t){
 if(cam_observer)cam_observer('C',cycles,PPC,hcmd,t,hcmd&64?t2count:t1,8,0);''')
src=src.replace(' holding.slot=slot;cam.push_back',''' if(cam_observer)cam_observer('P',cycles,PPC,holding.cmd,holding.time,holding.cmd&64?t2count:t1,slot,0);
 holding.slot=slot;cam.push_back''')
src=src.replace('  u8 cmd=e.cmd;unsigned a=cmd&15;','''  u8 cmd=e.cmd;unsigned a=cmd&15;
  if(cam_observer)cam_observer('F',cycles,PPC,cmd,e.time,value,e.slot,0);''')
P('observer.inc').write_text(src)
s=P('../coord51/main.cpp').read_text().replace('#include "core58.inc"','#include "observer.inc"')
s=s.replace('static unsigned written=0;','''static ofstream hso, ports;
static void cam_log(char k,u64 t,u16 pc,u8 cmd,u16 target,u16 now,unsigned slot,u16 x){
 hso<<k<<';'<<dec<<t<<';'<<hex<<pc<<dec<<';'<<unsigned(cmd)<<';'<<target<<';'<<now<<';'<<slot<<'\\n';
}
static unsigned written=0;''')
s=s.replace(' if(written>=50000)return;',""" if(wr && a==0x6041)ports<<dec<<t<<';'<<hex<<pc<<dec<<';'<<int(v)<<'\\n';
 if(written>=50000)return;""")
s=s.replace(' ofstream dtc(dir/"dtc_read.csv");',''' hso.open(dir/"hso.csv");hso<<"kind;cycle;pc;cmd;target;now;slot\\n";c.cam_observer=&cam_log;
 ports.open(dir/"out6041.csv");ports<<"cycle;pc;byte\\n";
 ofstream ig(dir/"native_ign.csv");
 string header="w20,w1a,b49,b6,b7,c5,bb,c7,cd,d2,ad,ae,af,445a,445e,4472,4646,466f,4670,4642,38,3a,3c,3e,40,62,60,80,94,96,a6,a8,b1,b2,b3,46a7,46a9,r39,r3d,4645,b4,464b";
 ig<<"cycle;pc;exec;next";
 replace(header.begin(),header.end(),',',' ');istringstream hs(header);vector<string> names;for(string a;hs>>a;)names.push_back(a);
 for(const auto &a:names)ig<<';'<<a;
 for(const auto &a:names)ig<<';'<<a<<"_after";
 ig<<'\\n';
 auto wi=[&](unsigned a){return unsigned(c.mem[a])+256u*c.mem[(a+1)&65535];};
 auto fields=[&](){string r;for(auto f:{0x10020,0x1001a,0x49,0xb6,0xb7,0xc5,0xbb,0xc7,0xcd,0xd2,0xad,0xae,0xaf,0x1445a,0x1445e,0x14472,0x4646,0x466f,0x14670,0x4642,0x10038,0x1003a,0x1003c,0x1003e,0x10040,0x10062,0x10060,0x10080,0x10094,0x10096,0xa6,0xa8,0xb1,0xb2,0xb3,0x146a7,0x146a9,0x39,0x3d,0x4645,0xb4,0x464b})r+=';'+to_string(f&65536?wi(f&65535):unsigned(c.mem[f]));return r;};
 ofstream dtc(dir/"dtc_read.csv");''')
s=s.replace('   step(c);\n   if(dprobe)','''   static const set<unsigned> ins={0xa2a1,0xa2b7,0xa2c5,0xa2df,0xa3da,0xa3dd,0xa3e0,0xa3e3,0xa3e6,0xa383,0xa386,0xa389,0xa3c4,0xa3cc,0xa3cf,0xd19d,0xd32f,0xe594,0xe597,0xe59e,0xe5a3,0xe5b9,0xe5be,0xe5c6,0xe5dd,0xe5e2,0xe5e9,0xe5ec,0xe5f2,0xe634,0xe657,0xe745,0xe74f,0xe7a0,0xe7ad,0xe7fc,0xe803,0xe808,0xe80d,0xe811,0xe816,0xdc84,0xdc8a,0xdcbb,0xdcd4,0xdcd9,0xdcf4,0xdcff,0xdd06,0xdd09,0xdd0f,0xdd12,0xddcf,0xdde6,0xddeb};
   bool igprobe=ins.count(pc);auto pre=igprobe?fields():string();auto ct=c.cycles;
   step(c);
   if(igprobe)ig<<dec<<ct<<';'<<hex<<pc<<';'<<c.PPC<<';'<<c.PC<<dec<<pre<<fields()<<'\\n';
   if(dprobe)''')
P('native.cpp').write_text(s)
for name,value in [('hold',None),('step',300),('high',450)]:
 lines=[a for a in P('../agent_fuel_reachability/scenario.csv').read_text().splitlines() if int(a.split(';')[0])<50000000 and not a.startswith('5200000;ADC;0;')]
 if value is not None:
  lines.append(f'5200000;ADC;0;{value}')
 P(name+'.csv').write_text('\n'.join(sorted(lines,key=lambda a:int(a.split(';')[0])))+'\n')
