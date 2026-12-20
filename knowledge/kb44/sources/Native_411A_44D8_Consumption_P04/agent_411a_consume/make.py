from pathlib import Path
p=Path(__file__).resolve().parent
s=(p.parent/'agent_411a_native/passive.cpp').read_text()
key='   step(c);'
assert s.count(key)==1
s=s.replace(key,'''   static ofstream ct(dir/"consumption.csv");
   static bool initialized=(ct<<"cycle;pc;next;flags_before;flags_after;b6;w4116;w4118;w411a;w455a;floor;r42_before;r42_after;r38_before;r38_after;w44d8_before;w44d8_after;w4472\\n",true);
   bool trace=(pc>=0xe49c&&pc<=0xe4d5)||pc==0xcce4||pc==0xccee;
   int a38=0,a42=0,a44=0,ps=0;
   if(trace){a38=w(0x38);a42=w(0x42);a44=w(0x44d8);ps=c.PSW;}
   step(c);
   if(trace&&pc==c.PPC){
    auto base=w(0x68);
    ct<<dec<<cy<<';'<<hex<<pc<<';'<<c.PC<<dec<<';'<<ps<<';'<<c.PSW<<';'<<int(c.mem[0xb6])<<';'<<w(0x4116)<<';'<<w(0x4118)<<';'<<w(0x411a)<<';'<<w(0x455a)<<';'<<w((base+0x1a)&65535)<<';'<<a42<<';'<<w(0x42)<<';'<<a38<<';'<<w(0x38)<<';'<<a44<<';'<<w(0x44d8)<<';'<<w(0x4472)<<'\\n';
   }
''')
(p/'consume.cpp').write_text(s)
src=p.parent/'agent_411a_native/steady4800late.csv'
with src.open() as f,(p/'control.csv').open('w') as out:
 for x in f:
  if x!='1430000000;ADC;0;180\n':out.write(x)
