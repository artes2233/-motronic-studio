// Observational layer: only the existing CPU accessor results, and passive mem snapshots.
// Not a physical bus trace. One record per executed instruction, after IRQ fetch.
struct Operand {u64 tick;u16 pc,address;u8 width;u16 value;bool write;};
static std::array<Operand,64> operands;static size_t op_count;
static void operand_record(u64 tick,u16 pc,u16 addr,u8 width,u16 value,bool wr){
 if(op_count>=operands.size())throw runtime_error("operand limit");
 operands[op_count++]={tick,pc,addr,width,value,wr};
}
static void witness_header(bounded::File& out){out<<"step;fetch_tick;exec_tick;end_tick;pc;next_pc;opcode;psw_before;psw_after;r42_before;r42_after;ram44d8_before;ram44d8_after;accesses\n";}
static void witness_step(mcs96_device& c,unsigned seq,bounded::File& suffix,bounded::File& prefix){
 c.tick();auto start=c.cycles;c.do_exec_full(); // actual instruction fetch, may dispatch IRQ first
 auto pc=c.PPC;auto exec=c.cycles;auto op=c.inst_state;
 bool watch=(pc>=0xe290&&pc<=0xe515);
 auto& out=pc<0xe37f?prefix:suffix;
 auto word=[&](u16 a){return unsigned(c.mem[a])+256u*c.mem[a+1];};
 unsigned psw=c.PSW, r42=word(0x42), ram=word(0x44d8);
 if(watch){op_count=0;c.operand_observer=operand_record;}
 c.do_exec_full();c.operand_observer=nullptr;
 if(c.inst_state<0x200)throw runtime_error("incomplete instruction");
 if(watch){
  out<<dec<<seq<<';'<<start<<';'<<exec<<';'<<c.cycles<<';'<<hex<<pc<<';'<<c.PC<<';'<<op<<';'<<psw<<';'<<c.PSW<<dec<<';'<<r42<<';'<<word(0x42)<<';'<<ram<<';'<<word(0x44d8)<<';';
  for(size_t i=0;i<op_count;i++){auto a=operands[i];if(a.pc!=pc||a.tick!=exec)throw runtime_error("unexpected accessor phase");
   if(i)out<<',';out<<(a.write?'W':'R')<<unsigned(a.width)<<':'<<hex<<a.address<<':'<<a.value<<dec;}
  out<<'\n';
 }
 c.tick(); // same sequencing as original step()
}
