from pathlib import Path
s=Path('dot35/main.cpp').read_text()
a=' size_t ev=0;u64 edge=period;'
assert s.count(a)==1
s=s.replace(a,''' ofstream acc(dir/"accumulator_runtime.csv"), deferred(dir/"deferred_pc.csv");
 acc<<"start_cycle;end_cycle;B6;release;cfg;idx;mask;raw4472;r42;ram44d8;seed;increment;q_expected;q_actual;sum_expected;sum_actual;status\\n";
 deferred<<"step;cycle;requested_pc;executed_pc;irq_requested_before;pending_irq_before;pending1_before;psw_before\\n";
 struct Probe {bool active=false;u64 t=0;unsigned b6=0,rel=0,cfg=0,idx=0,mask=0,rpm=0,v=0,final=0;u32 seed=0;} p;
 unsigned pass=0,fail=0,unpaired=0,deferrals=0;
 auto w=[&](unsigned a){return unsigned(c.mem[a])+256u*c.mem[a+1];};
 auto sumram=[&](){return u32(w(0x44da))|(u32(w(0x44dc))<<16);};
 size_t ev=0;u64 edge=period;''')
a='auto reset=c.resets;step(c);'
assert s.count(a)==1
s=s.replace(a,'''auto reset=c.resets;
   u16 requested=c.PC;bool probe=requested==0xe518||requested==0xe594;
   Probe pre;unsigned end_q=0,end_9c=0;bool irq=false;unsigned pend=0,pend1=0,psw=0;
   if(probe){pre={true,c.cycles,c.mem[0xb6],unsigned(c.mem[0x9c]&1),c.mem[0x4004],w(0x8e),c.mem[0xda],w(0x4472),w(0x42),w(0x44d8),sumram()};end_q=c.mem[0x4648];end_9c=c.mem[0x9c];irq=c.irq_requested;pend=c.pending_irq;pend1=c.pending1;psw=c.PSW;}
   step(c);
   if(probe&&c.PPC!=requested){++deferrals;deferred<<dec<<n<<';'<<pre.t<<';'<<hex<<requested<<';'<<c.PPC<<';'<<dec<<irq<<';'<<pend<<';'<<pend1<<';'<<psw<<'\\n';}
   if(c.PPC==0xe518){if(!probe||requested!=0xe518||p.active)++unpaired;else p=pre;}
   if(c.PPC==0xe594){
    if(!p.active||!probe||requested!=0xe594)++unpaired;
    else {
     bool skip=p.b6&8,special=!skip&&(p.b6&4);bool valid=p.idx<8;
     bool masked=valid&&!skip&&!special&&!(p.cfg&0x40)&&(p.mask&rom[0x176+p.idx]);
     unsigned cap=p.rpm?unsigned(std::min<uint64_t>(65535,240000000ull/p.rpm)):65535;
     u32 inc=skip||masked?0:special?u32(6*int(int16_t(p.v))):std::min(p.v,cap);
     u32 total=p.seed+inc;unsigned q=!skip&&p.rel?std::min(255u,total>>8):0;u32 expected=total-256u*q;
     bool ok=valid&&p.final==p.v&&pre.final==p.final&&pre.v==p.v&&pre.seed==expected&&end_q==q&&!(end_9c&1);
     acc<<dec<<p.t<<';'<<pre.t<<';'<<p.b6<<';'<<p.rel<<';'<<p.cfg<<';'<<p.idx<<';'<<p.mask<<';'<<p.rpm<<';'<<p.v<<';'<<p.final<<';'<<p.seed<<';'<<inc<<';'<<q<<';'<<end_q<<';'<<expected<<';'<<pre.seed<<';'<<(ok?"PASS":"FAIL")<<'\\n';
     if(ok)++pass;else ++fail;p.active=false;
    }
   }''')
a=' row(n);\n for(unsigned p=0;'
assert s.count(a)==1
s=s.replace(a,''' row(n);
 cerr<<dec<<"ACC_RUNTIME pass="<<pass<<" fail="<<fail<<" unpaired="<<unpaired<<" deferred="<<deferrals<<" pending="<<p.active<<"\\n";
 if(fail||unpaired||p.active||!pass)rc=5;
 for(unsigned p=0;''')
Path('runtime.cpp').write_text(s)
