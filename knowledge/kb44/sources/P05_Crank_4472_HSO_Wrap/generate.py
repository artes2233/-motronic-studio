from pathlib import Path as P
src=P('../agent_ignition_modes/observer.inc').read_text()
src=src.replace('void (*cam_observer)', 'void (*timer_obs)(char,u64,u16,u16,u16,u16)=nullptr;\nvoid (*cam_observer)')
src=src.replace('  fire(true,t2count);','  fire(true,t2count);') # match below
src=src.replace(' fire(true,t2count);check_irq();',' if(timer_obs)timer_obs(t2count<old?\'W\':\'H\',cycles,PPC,t1,t2count,old);\n fire(true,t2count);check_irq();')
src=src.replace('if(++t1==0){ios1|=32;',"""if(++t1==0){if(timer_obs)timer_obs('U',cycles,PPC,t1,t2count,65535);ios1|=32;""")
src=src.replace('t2count=0;timer2_base=cycles;fire(true,0);',"""if(timer_obs)timer_obs('Z',cycles,PPC,t1,0,t2count);t2count=0;timer2_base=cycles;fire(true,0);""")
P('observer.inc').write_text(src)
base=P('../coord51/main.cpp').read_text().replace('if(pc==0x2fae){','if(pc==0x2fae && !getenv("NO_DIAG")){')
P("baseline.cpp").write_text(base)
s=base.replace('#include "core58.inc"','#include "observer.inc"')
s=s.replace('static unsigned written=0;',"""static ofstream hso, timer, rpm;
static void cam_log(char k,u64 t,u16 pc,u8 cmd,u16 target,u16 now,unsigned slot,u16 x){
 if(cmd==112||cmd==32)hso<<k<<';'<<dec<<t<<';'<<hex<<pc<<dec<<';'<<unsigned(cmd)<<';'<<target<<';'<<now<<';'<<slot<<'\\n';
}
static void timer_log(char k,u64 t,u16 pc,u16 t1,u16 t2,u16 old){
 timer<<k<<';'<<dec<<t<<';'<<hex<<pc<<dec<<';'<<t1<<';'<<t2<<';'<<old<<'\\n';
}
static unsigned written=0;""")
s=s.replace(' ofstream dtc(dir/"dtc_read.csv");',""" hso.open(dir/"hso.csv");hso<<"kind;cycle;pc;cmd;target;now;slot\\n";c.cam_observer=&cam_log;
 timer.open(dir/"timer.csv");timer<<"kind;cycle;pc;t1;t2;old\\n";c.timer_obs=&timer_log;
 rpm.open(dir/"speed.csv");rpm<<"cycle;pc;exec;next;t1;t2;28;2a;3c;3e;40;42;92;4466lo;4466hi;4472;ad;af;94;96;4472_after;92_after;28_after;3c_after;3e_after;40_after;42_after\\n";
 ofstream dtc(dir/"dtc_read.csv");""")
s=s.replace('   step(c);\n   if(dprobe)',"""   static const set<unsigned> ins={0x8b83,0xde84,0xdb85,0xdb8b,0xdb9d,0xdbbf,0xe024,0xe03c,0xe052,0xe05b,0xe745,0xe803,0xe811,0xdd09,0xdd12,0xddeb};
   bool tprobe=ins.count(pc);auto ct=c.cycles;
   auto w=[&](unsigned a){return unsigned(c.mem[a])+256u*c.mem[a+1];};
   string raw;
   if(tprobe){
    for(unsigned x:{unsigned(c.t1),unsigned(c.t2count),w(0x28),w(0x2a),w(0x3c),w(0x3e),w(0x40),w(0x42),w(0x92),w(0x4466),w(0x446a),w(0x4472),unsigned(c.mem[0xad]),unsigned(c.mem[0xaf]),w(0x94),w(0x96)})raw+=';'+to_string(x);
   }
   step(c);
   if(tprobe)rpm<<dec<<ct<<';'<<hex<<pc<<';'<<c.PPC<<';'<<c.PC<<dec<<raw<<';'<<w(0x4472)<<';'<<w(0x92)<<';'<<w(0x28)<<';'<<w(0x3c)<<';'<<w(0x3e)<<';'<<w(0x40)<<';'<<w(0x42)<<'\\n';
   if(dprobe)""")
P('native.cpp').write_text(s)
for name,offset in [('variable',0),('varshift',8),('constant',0)]:
 lines=[(int(x.split(';')[0]),x) for x in P('../agent_fuel_reachability/scenario.csv').read_text().splitlines() if int(x.split(';')[0])==0]
 speed=[]; start=120000+offset
 for g in range(850):
  h=1500 if name=='constant' or g<120 else 2400 if g<240 else 900
  speed.append((g,start,h))
  for i in range(1,117):
   t=start+i*h;lines.append((t,f'{t};HSI;1;{i%2}'))
  if g%2:
   t=start+3*h
   lines.extend(((t,f'{t};P23;0;0'),(t+5000,f'{t+5000};P23;0;1')))
  start+=h*120
 P(name+'.csv').write_text(''.join(x+'\n' for t,x in sorted(lines)))
 P(name+'.periods').write_text('rev;start;half\n'+''.join(f'{g};{t};{h}\n' for g,t,h in speed))
