from pathlib import Path
from heapq import merge
p=Path(__file__).resolve().parent
s=(p.parent/'agent_411a_native/native.cpp').read_text()
key='   step(c);'
assert s.count(key)==1
s=s.replace(key,'''   static ofstream life(dir/"lifecycle.csv");
   static bool lif=(life<<"cycle;pc;next;psw_before;psw_after;r1c_before;r1c_after;r1e_before;r1e_after;r20_before;r20_after;r24_before;r24_after;r26_before;r26_after;r38_before;r38_after;r3a_before;r3a_after;r42_before;r42_after;r6e;r6a;r68;w4112_before;w4112_after;w4114_before;w4114_after;w44de_before;w44de_after;w44ea;w44e2_before;w44e2_after;w44d4;w44d8;w44ec;c1;c2;b6;b7;bd;cd;d0;d2;d4;word8c;u4651;u464e;b464a;min_q;lo_lim;hi_lim;gain;tune_f8;u4539;adc6\\n",true);
   bool fop=pc==0xc689||pc==0xc69d||pc==0xc6a5||pc==0xc6b4||pc==0xc6c9||pc==0xc6e2||pc==0xc6f2||pc==0xce0a||pc==0xe40b||pc==0xe41a||pc==0xe41d||pc==0xe4d5||pc==0xc8b0||pc==0xc968||pc==0xcd5e||pc==0xcc2e||pc==0xcc33||pc==0xcc38||pc==0xcbca||pc==0xcbf4||pc==0xcbf8||pc==0xcbf9||pc==0xcc0f||pc==0xcc11||pc==0xcc21;
   auto w0=[&](unsigned a){return int(c.mem[a])+256*int(c.mem[a+1]);};
   int prev[14];
   if(fop){prev[0]=c.PSW;int j=1;for(int a:{0x1c,0x1e,0x20,0x24,0x26,0x38,0x3a,0x42,0x4112,0x4114,0x44de,0x44e2})prev[j++]=w0(a);}
   step(c);
   if(fop&&c.PPC==pc){auto r68=w0(0x68),r6a=w0(0x6a);life<<dec<<cy<<';'<<hex<<pc<<';'<<c.PC<<dec<<';'<<prev[0]<<';'<<c.PSW;
    int j=1;for(int a:{0x1c,0x1e,0x20,0x24,0x26,0x38,0x3a,0x42})life<<';'<<prev[j++]<<';'<<w0(a);
    for(int a:{0x6e,0x6a,0x68})life<<';'<<w0(a);
    for(int a:{0x4112,0x4114,0x44de})life<<';'<<prev[j++]<<';'<<w0(a);
    life<<';'<<w0(0x44ea)<<';'<<prev[j++]<<';'<<w0(0x44e2);
    for(int a:{0x44d4,0x44d8,0x44ec})life<<';'<<w0(a);
    for(int a:{0xc1,0xc2,0xb6,0xb7,0xbd,0xcd,0xd0,0xd2,0xd4})life<<';'<<int(c.mem[a]);
    life<<';'<<w0(0x8c)<<';'<<int(c.mem[0x4651])<<';'<<int(c.mem[0x464e])<<';'<<int(c.mem[0x464a])<<';'<<w0(r68+0x1c)<<';'<<w0(r68+0x24)<<';'<<w0(r68+0x22)<<';'<<int(c.mem[r68+0xcb])<<';'<<int(c.mem[r68+0xf8])<<';'<<int(c.mem[0x4539])<<';'<<int(c.mem[0x4640])<<'\\n';
   }
''')
(p/'trace.cpp').write_text(s)
f=p.parent/'agent_411a_native/adc3_800.csv'
with f.open() as a,(p/'late_adc6.csv').open('w') as o:
 for _,x in merge(((int(x.partition(';')[0]),x) for x in a),((1200000000,'1200000000;ADC;6;1000\n'),)):o.write(x)
