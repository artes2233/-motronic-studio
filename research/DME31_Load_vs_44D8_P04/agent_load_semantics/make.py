from pathlib import Path
p=Path(__file__).resolve().parent
s=(p.parent/'coord49/main.cpp').read_text()
s=s.replace('   auto reset=c.resets;step(c);','''   static ofstream ls(dir/"load_observe.csv");
   static bool lh=(ls<<"cycle;pc;next;pre_d2;post_d2;post_d3;post_cd;ce_before;ce_after;d0_before;d0_after;src_r42;r42_after;w44d8;r48;b6;cd;45a;weight;rem_before;rem_after;r27;r1e;r1c;pre_r20;post_r20;4472;464a;464e;44e2;44d4;1326;runtime_ptr\\n",true);
   bool sseen=(pc==0xe255||pc==0xe25a||pc==0xe28f||pc==0xe294||pc==0xe2e8||pc==0xbeb9||pc==0xbec4||pc==0x9a52||pc==0x9a55||pc==0x9a65||pc==0xc6c9||pc==0xe40b||pc==0xe4d5);
   auto w=[&](int a){return unsigned(c.mem[a])+256u*c.mem[a+1];};
   auto at=c.cycles;unsigned b2=0,ce=0,d0=0,x42=0,rem=0,rt20=0;
   if(sseen){b2=c.mem[0xd2];ce=w(0x44ce);d0=w(0x44d0);x42=w(0x42);rem=c.mem[0x4661];rt20=c.mem[0x20];}
   auto reset=c.resets;step(c);
   if(sseen&&c.PPC==pc){
    ls<<dec<<at<<';'<<hex<<pc<<';'<<c.PC<<dec;
    for(unsigned u:{b2,unsigned(c.mem[0xd2]),unsigned(c.mem[0xd3]),unsigned(c.mem[0xcd]),ce,w(0x44ce),d0,w(0x44d0),x42,w(0x42),w(0x44d8),w(0x48),unsigned(c.mem[0xb6]),unsigned(c.mem[0xcd]),w(0x455a),unsigned(c.mem[0x4662]),rem,unsigned(c.mem[0x4661]),unsigned(c.mem[0x27]),w(0x1e),w(0x1c),rt20,unsigned(c.mem[0x20]),w(0x4472),unsigned(c.mem[0x464a]),unsigned(c.mem[0x464e]),w(0x44e2),w(0x44d4),w(0x26),w(0x68)})ls<<';'<<u;
    ls<<'\\n';
   }''')
(p/'trace.cpp').write_text(s)
