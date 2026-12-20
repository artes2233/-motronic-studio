from pathlib import Path
p=Path(__file__).resolve().parent
root=p.parent
c=(root/'coord47/candidate/core58.inc').read_text()
c=c.replace('void commit(u16 t){','void (*watch_commit)(u64,u16,u16,u16,u8)=nullptr;\nvoid commit(u16 t){\n if(watch_commit)watch_commit(cycles,PPC,t,t1,hcmd);')
(p/'core58.inc').write_text(c)
s=(root/'coord49/main.cpp').read_text()
s=s.replace('static unsigned written=0;', '''static unsigned written=0;
static ofstream hso_commits;
static void watch_hso(u64 t,u16 pc,u16 compare,u16 t1,u8 cmd){hso_commits<<dec<<t<<';'<<hex<<pc<<';'<<int(cmd)<<dec<<';'<<t1<<';'<<compare<<'\\n';}''')
s=s.replace(' c.device_reset();c.mux_enabled=', ' hso_commits.open(dir/"hso_commits.csv");hso_commits<<"cycle;pc;command_hex;t1;compare\\n";c.watch_commit=watch_hso;\n c.device_reset();c.mux_enabled=')
key='   auto reset=c.resets;step(c);'
s=s.replace(key,'''   static ofstream proto(dir/"mode_trace.csv");
   static bool ph=(proto<<"cycle;pc;next;before_b8;after_b8;c5;b6;w44d8;raw0f6;mark4564;T1;byte4649;r76;r8e\\n",true);
   auto bt=c.cycles;auto b8=c.mem[0xb8];
   auto reset=c.resets;step(c);
   if(c.PPC==pc&&(pc==0xe3fc||pc==0xe4d5||pc==0xe4fa||pc==0xe4ff||pc==0xe504||pc==0xe618||pc==0xe61d||pc==0xe622||pc==0xe950||pc==0xe988||pc==0x8f9a||pc==0x8fa8||pc==0x8e83||pc==0x31fb)){
    proto<<dec<<bt<<';'<<hex<<pc<<';'<<c.PC<<dec<<';'<<int(b8)<<';'<<int(c.mem[0xb8])<<';'<<int(c.mem[0xc5])<<';'<<int(c.mem[0xb6])<<';'<<(c.mem[0x44d8]+256*c.mem[0x44d9])<<';'<<c.board.high<<';'<<(c.mem[0x4564]+256*c.mem[0x4565])<<';'<<c.t1<<';'<<int(c.mem[0x4649])<<';'<<int(c.mem[0x76])<<';'<<int(c.mem[0x8e])<<'\\n';
   }''')
(p/'native.cpp').write_text(s)
