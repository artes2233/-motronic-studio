from pathlib import Path
def edit(file,old,new):
    p=Path(file)
    b=p.read_bytes()
    e=b'\r\n' if b'\r\n' in b else b'\n'
    s=b.decode().replace('\r\n','\n')
    assert s.count(old)==1,(file,old,s.count(old))
    p.write_bytes(s.replace(old,new).replace('\n',e.decode()).encode())
edit('core58.inc',
    'if(ram_observer && PPC==0x2d5a)ram_observer(cycles,PPC,a,mem[a],false);}',
    '''if(ram_observer && PPC==0x2d5a)ram_observer(cycles,PPC,a,mem[a],false);
#ifdef MOTRONIC_ZERO_RAM_OBSERVE
 if(data_read && a>=0x54FC && a<0x5ECE)data_read(cycles,PPC,a,mem[a]);
#endif
 }''')
edit('engine.cpp',
    ' const auto k=owner[addr];',
    '''#ifdef MOTRONIC_ZERO_RAM_OBSERVE
 if(addr<0x54FC||addr>=0x5ECE)return; // This observer admits RAM only.
 const auto k=owner[addr+0x9A00];
#else
 const auto k=owner[addr];
#endif''')
edit('engine.cpp',
    '   cout<<"OFF "<<slot<<" "<<c.cycles<<endl;return 0;',
    '''#ifdef MOTRONIC_ZERO_RAM_OBSERVE
   unsigned same_bodies=0;
   for(const auto &r:ranges){
    bool same=true;
    for(auto a=r.begin;a<r.end;++a)if(rom[a-0x8000]!=c.mem[a-0x9A00]){same=false;break;}
    if(same)++same_bodies;
   }
   cerr<<"RAM_MAP_COPY "<<same_bodies<<" "<<unsigned(c.mirror);
   for(auto a:{0x68,0x6a,0x6c,0x6e})cerr<<" "<<(unsigned(c.mem[a])+(unsigned(c.mem[a+1])<<8));
   cerr<<'\\n';
#endif
   cout<<"OFF "<<slot<<" "<<c.cycles<<endl;return 0;''')
