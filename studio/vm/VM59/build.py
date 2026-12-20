from pathlib import Path as P
import subprocess
s=P('../VM58/main58.cpp').read_text()
i=s.index(' size_t ev=')
s=s[:i]+r'''
 ofstream diag(dir/"diagnostics.csv");
 diag<<"event;cycle;pc_hex;fifo;hold;extra;pending;psw;t1;t2;r1c;r1e;r20;r9c;ram458a;ram458c;ram458e;prev_pc_hex\n";
 unsigned records=0;u16 hist[24]{};unsigned cursor=0;
 auto record_state=[&](const char* kind,u16 pc){
  if(records++>=8192)return; auto word=[&](unsigned a){return c.mem[a]+256*c.mem[a+1];};
  diag<<kind<<';'<<dec<<c.cycles<<';'<<hex<<pc<<dec<<';'<<c.captures.size()<<';'<<int(c.hsi_valid)<<';'<<int(c.extra_hsi)<<';'<<int(c.pending_irq)<<';'<<int(c.PSW)<<';'<<c.t1<<';'<<c.t2count;
  for(int a:{28,30,32,156,0x458a,0x458c,0x458e})diag<<';'<<word(a);
  diag<<';'<<hex;
  for(unsigned i=0;i<24;i++)diag<<hist[(cursor+i)%24]<<' ';
  diag<<'\n';
 };
''' +s[i:]
s=s.replace('while(ev<changes.size()&&changes[ev].t<=dev.cycles)apply_event(dev,changes[ev++]);','''while(ev<changes.size()&&changes[ev].t<=dev.cycles){
    auto lost=dev.capture_drops;
    bool extra=dev.extra_hsi;
    apply_event(dev,changes[ev++]);
    if(dev.capture_drops!=lost)record_state("lost",dev.PPC);
    if(!extra&&dev.extra_hsi)record_state("ninth",dev.PPC);
   }''')
s=s.replace('auto reset=c.resets;step(c);','''if(c.mem[c.PC]==255)record_state("ff",c.PC);
   hist[cursor++%24]=c.PC;
   auto reset=c.resets;step(c);
   if(reset!=c.resets)record_state("reset",c.reset_pc);''')
s=s.replace('if(!packets.flush()', 'if(!diag.flush()||!packets.flush()')
P('main59.cpp').write_text(s)
subprocess.run('g++ -I../VM58 -I../VM56 -O2 -static -fwrapv -municode -std=c++17 -Wl,--stack,8388608 main59.cpp -o VM405_59.exe'.split(),check=True)

