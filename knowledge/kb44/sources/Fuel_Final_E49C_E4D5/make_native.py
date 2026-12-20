from pathlib import Path
s=Path('../coord51/main.cpp').read_text()
key=' ofstream dtc(dir/"dtc_read.csv");'
assert s.count(key)==1
s=s.replace(key,''' ofstream finalfuel(dir/"fuel_final.csv");
 finalfuel<<"cycle;pc;r42;ram411a;ram455a;b6;min;r38;ram44d8;next;r42_after;r38_after;ram44d8_after\\n";
'''+key)
key='   step(c);\n   if(dprobe)'
assert s.count(key)==1
s=s.replace(key,'''   auto wff=[&](unsigned a){return unsigned(c.mem[a])+256u*c.mem[(a+1)&65535];};
   const bool ff=pc>=0xe49c&&pc<=0xe4d5;
   if(ff)finalfuel<<dec<<c.cycles<<';'<<hex<<pc<<dec<<';'<<wff(0x42)<<';'<<wff(0x411a)<<';'<<wff(0x455a)<<';'<<unsigned(c.mem[0xb6])<<';'<<wff((wff(0x68)+0x1a)&65535)<<';'<<wff(0x38)<<';'<<wff(0x44d8);
   step(c);
   if(ff)finalfuel<<';'<<hex<<c.PC<<dec<<';'<<wff(0x42)<<';'<<wff(0x38)<<';'<<wff(0x44d8)<<'\\n';
   if(dprobe)''')
Path('native.cpp').write_text(s)
