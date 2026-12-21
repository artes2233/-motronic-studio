from pathlib import Path
def edit(fn,a,b):
 p=Path(fn);x=p.read_bytes();e=b'\r\n' in x;s=x.decode().replace('\r\n','\n');assert s.count(a)==1,(fn,a);s=s.replace(a,b)
 p.write_bytes(s.replace('\n','\r\n' if e else '\n').encode())
edit('core58.inc','void commit(u16 t){',r'''#ifdef MOTRONIC_BD9E_OBSERVE
struct BdRow {const char* kind=nullptr;u64 tick=0;u16 pc=0;unsigned one=0,two=0,three=0,four=0;u16 t1=0,t2=0,lag=0,r94=0,r5c=0,r1c=0;unsigned ios=0;};
std::array<BdRow,4096> bd_trace{};unsigned bd_used=0;bool bd_record=false;
u16 bd_word(unsigned off)const{return u16(mem[off]|(unsigned(mem[off+1])<<8));}
static bool bd_hso0(unsigned cmd){return (cmd&15)==0||(cmd&15)==6;}
void bd_event(const char* kind,u16 pc,unsigned one,unsigned two,unsigned three,unsigned four){
 if(!bd_record)return;
 bd_trace[bd_used++%bd_trace.size()]={kind,cycles,pc,one,two,three,four,t1,t2count,bd_word(0x46c4),bd_word(0x94),bd_word(0x5c),bd_word(0x1c),ios0&1u};
}
void bd_dump()const{
 auto start=bd_used>bd_trace.size()?bd_used-bd_trace.size():0;
 for(unsigned i=start;i<bd_used;++i){auto& r=bd_trace[i%bd_trace.size()];std::fprintf(stderr,"BDTRACE %s %llu %04X %u %u %u %u T1=%04X T2=%04X C4=%u R94=%04X R5C=%04X R1C=%04X H=%u\n",r.kind,(unsigned long long)r.tick,r.pc,r.one,r.two,r.three,r.four,r.t1,r.t2,r.lag,r.r94,r.r5c,r.r1c,r.ios);}
}
#endif
void commit(u16 t){
#ifdef MOTRONIC_BD9E_OBSERVE
 if(bd_hso0(hcmd))bd_event("COMMIT",PPC,hcmd,t,holding_valid,cam.size());
#endif''')
edit('core58.inc',' holding.slot=slot;cam.push_back(holding);holding_valid=false;', '''#ifdef MOTRONIC_BD9E_OBSERVE
 if(bd_hso0(holding.cmd))bd_event("PROMOTE",PPC,holding.cmd,holding.time,slot,cam.size());
#endif
 holding.slot=slot;cam.push_back(holding);holding_valid=false;''')
edit('core58.inc','  e.at=(e.time==next);return;','''#ifdef MOTRONIC_BD9E_OBSERVE
  if(bd_hso0(e.cmd)&&e.time==next)bd_event("SCAN_EQ_NEXT",PPC,e.cmd,e.time,e.slot,e.at);
#endif
  e.at=(e.time==next);return;''')
edit('core58.inc','  bool hit=e.at&&e.time==value;e.at=0;','''  bool hit=e.at&&e.time==value;
#ifdef MOTRONIC_BD9E_OBSERVE
  if(bd_hso0(e.cmd)&&e.time==value)bd_event("ACTUAL_EQ",PPC,e.cmd,e.time,e.slot,e.at);
#endif
  e.at=0;''')
edit('engine.cpp','   step(c);c.board.advance(c.cycles);','''#ifdef MOTRONIC_BD9E_OBSERVE
   c.bd_record=(slot>=510);
   const auto bp=c.PC;const auto bt=c.cycles;const auto bc4=c.bd_word(0x46c4);const auto bt2=c.t2count;const auto bi=c.ios0&1u;
   if(bp==0xdc8f||bp==0xdcff||bp==0xdd03||bp==0xdd06||bp==0xdd09||bp==0xdd0f||bp==0xdd12||bp==0xde31||bp==0xd87e||bp==0xd88a||bp==0xbdec||bp==0xbd9e)c.bd_event("PRE",bp,0,0,0,0);
#endif
   step(c);c.board.advance(c.cycles);
#ifdef MOTRONIC_BD9E_OBSERVE
   if(c.resets){c.bd_event("RESET",c.reset_pc,bc4,bt2,bi,0);c.bd_dump();}
   else if(c.bd_word(0x46c4)!=bc4)c.bd_event("C4_CHANGE",c.PPC,bc4,c.bd_word(0x46c4),(unsigned)(c.cycles-bt),0);
   if((c.ios0&1u)!=bi)c.bd_event("HSO0_CHANGE",c.PPC,bi,c.ios0&1u,bt2,c.t2count);
#endif''')
