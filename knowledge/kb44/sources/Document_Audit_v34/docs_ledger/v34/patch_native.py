from pathlib import Path
p=Path(__file__).parent
src=(p.parent.parent/'coord51/main.cpp').read_text()
before='   step(c);\n   if(dprobe)'
assert src.count(before)==1

src=src.replace('   step(c);\n   if(dprobe)',r"""   bool dt=pc==0x9640||pc==0x964c||pc==0x964f||pc==0x8f0a||pc==0x8f17||pc==0xe8fd||pc==0xe90a;
   auto log_dt=[&](){for(unsigned r:{0xd5u,0x1au,0x1cu,0x38u,0x48u,0x49u,0x4649u}){auto v=unsigned(c.mem[r]);if(r==0x1a||r==0x48)v|=unsigned(c.mem[r+1])<<8;std::cout<<','<<std::hex<<v;}};
   if(dt){std::cout<<"DT,"<<std::dec<<n<<','<<c.cycles<<','<<std::hex<<pc;log_dt();}
   step(c);
   if(dt){std::cout<<','<<std::hex<<c.PC;log_dt();std::cout<<std::dec<<'\n';}
   if(dprobe)""")
(p/'native_observer.tmp.cpp').write_text(src)
