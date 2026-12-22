from pathlib import Path
p=Path('engine.cpp')
b=p.read_bytes();e=b'\r\n' if b'\r\n' in b else b'\n'
s=b.decode().replace('\r\n','\n')
s='#include <map>\n#include <tuple>\n'+s
key='struct Event {u64 tick; unsigned count,pc,address,value;};'
assert s.count(key)==1
s=s.replace(key,'''struct GateRange{u64 count=0,first=0,last=0;};
static std::map<std::tuple<u16,u16,unsigned,unsigned>,GateRange> gates;
'''+key)
key='   step(c);c.board.advance(c.cycles);'
assert s.count(key)==1
s=s.replace(key,key+'''
   switch(c.PPC){
   case 0x9740:case 0x9744:case 0x9753:case 0x976E:case 0x9775:case 0x97B9:
   case 0x9849:case 0x9857:case 0x98C0:case 0x98D3:case 0x98E6:case 0x99C0:case 0x99CA:case 0x9A16:{
    auto &d=gates[{c.PPC,c.PC,c.mem[0xB6]&4u,c.mem[0xBF]&0x41u}];
    if(!d.count)d.first=c.cycles;
    d.last=c.cycles;
    ++d.count;
    break;
   }default:break;
   }''')
key="   cerr<<'\\n';\n#endif"
assert s.count(key)==1
s=s.replace(key,'''   cerr<<'\\n';
   for(const auto &g:gates){
    const auto [pc,next,b6,bf]=g.first;
    const auto &d=g.second;
    cerr<<"Z_GATE "<<pc<<" "<<next<<" "<<b6<<" "<<bf<<" "<<d.count<<" "<<d.first<<" "<<d.last<<'\\n';
   }
#endif''')
p.write_bytes(s.replace('\n',e.decode()).encode())
