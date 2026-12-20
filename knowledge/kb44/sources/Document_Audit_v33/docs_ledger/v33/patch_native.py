from pathlib import Path
p=Path(__file__).parent
src=(p.parent.parent/'coord51/main.cpp').read_text()
before='   step(c);\n   if(dprobe)'
assert src.count(before)==1
src=src.replace('   step(c);\n   if(dprobe)',r'''   bool dw=(pc>=0xa389&&pc<=0xa3c4)||pc==0xe74f||pc==0xe759||pc==0xe7a0||(pc>=0xe7ff&&pc<=0xe810)||pc==0xdcbb||pc==0xdcf4||pc==0xdd09;
   auto save_dw=[&](){
     for(unsigned r:{0x38u,0x39u,0x3au,0x3cu,0x3eu,0x40u,0x49u,0x62u,0x80u,0x94u,0x96u,0x4456u,0x445au,0x4472u,0x4646u}){
       auto v=unsigned(c.mem[r]);if(r!=0x49&&r!=0x4646)v|=unsigned(c.mem[r+1])<<8;
       std::cout<<','<<std::hex<<v;
     }
     for(unsigned r:{0x38u,0x62u}){
       auto q=unsigned(c.mem[r])|(unsigned(c.mem[r+1])<<8);
       for(unsigned base:{0x4402u,0x4404u}){
         auto adr=(base+q)&65535;
         auto v=unsigned(c.mem[adr])|(unsigned(c.mem[(adr+1)&65535])<<8);
         std::cout<<','<<std::hex<<v;
       }
     }
   };
   if(dw){std::cout<<"DW,"<<std::dec<<n<<','<<c.cycles<<','<<std::hex<<pc;save_dw();}
   step(c);
   if(dw){std::cout<<','<<std::hex<<c.PC;save_dw();std::cout<<std::dec<<'\n';}
   if(dprobe)''')
(p/'native_observer.tmp.cpp').write_text(src)
