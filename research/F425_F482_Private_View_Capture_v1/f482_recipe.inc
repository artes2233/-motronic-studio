/* This is an offline emulator host read view, not a guest instruction or writer.
   Exactly one already qualified data operand, never an image or RF mutation. */
static constexpr u16 TARGET=0xf482, TARGET_PC=0x36f0;
static constexpr u64 TARGET_TICK=5516150;
static constexpr unsigned TARGET_STEP=414806, ORIGINAL=66, EFFECTIVE=67;
static constexpr unsigned TARGET_NATIVE_SEQ=449;
static bool treatment=false,guard_input=false,route_entry=false,route_low=false,route_high=false;
static bool guard_context=false,view_live=false,view_removed=false;
static bool ad_watch=false,ad_origin=false,ad_compare_this=false;
static unsigned hits=0,ad_extra=0;
static File *view_events=nullptr,*view_reads=nullptr,*ad_chain=nullptr,*ad_steps=nullptr;
static const char* view_mode(){return treatment?"PRIVATE_F482_READ_VIEW":"STOCK_CONTROL";}
static void start_primary_route(const State& before,u16 request,u64 tick,u16 retired,u16 next){
 if(active==1&&request==0xa3da&&retired==0xa3da&&next==0x363d&&tick==5514472&&
   before[R1A]==0x8254&&before[CD]==66&&before[D2]==30&&before[B6]==0&&before[R20]==32872)
     route_entry=true;
}
static void route_read(u16 pc,u16 req,u16 got,u8 stock,bool write){
 if(active!=1||!route_entry||write||pc!=0x3657||req!=got)return;
 if(got==0xf942){need(stock==0x25,"F425 little-endian target byte");route_low=true;}
 if(got==0xf943){need(route_low&&stock==0xf4,"F425 little-endian map high byte");route_high=true;}
}
static void view_context(const State& before,u16 request,u64 tick){
 guard_context=false;
 if(step_no!=TARGET_STEP)return;
 need(request==TARGET_PC&&tick==TARGET_TICK&&active==1&&route_entry&&route_low&&route_high&&guard_input,
      "exact native F425 context was not reproduced before the view");
 need(before[CD]==66&&before[D2]==30&&before[B6]==0&&before[AD]==66&&before[AF]==66&&
      before[R1A]==0x8256&&before[R4C]==TARGET&&before[R4E]==61&&before[R20]==32872,
      "exact F482 working state was not reproduced");
 guard_context=true;
}
static void view_transition(const char* phase,u64 tick,unsigned from,unsigned to){
 view_events->line()<<dec<<view_events->rows<<';'<<phase<<';'<<tick<<';'<<step_no<<';'
                    <<hex<<TARGET_PC<<';'<<TARGET<<dec<<';'<<from<<';'<<to<<'\n';
}
static u8 lifetime_view(u64 tick,u16 ppc,u16 want,u16 got,u8 stock){
 if(step_no!=TARGET_STEP||ppc!=TARGET_PC||want!=TARGET||got!=TARGET)return stock;
 need(!hits&&!view_live&&!view_removed&&guard_context&&in_opcode&&fetched_pc==TARGET_PC&&
      tick==TARGET_TICK&&stock==ORIGINAL&&bus->rows+1==TARGET_NATIVE_SEQ,"fixed F482 operand guard");
 ++hits;
 const unsigned effective=treatment?EFFECTIVE:ORIGINAL;
 if(treatment){
  view_live=true;
  view_transition("APPLY",tick,ORIGINAL,EFFECTIVE);
 }
 view_reads->line()<<dec<<view_reads->rows<<';'<<bus->rows+1<<';'<<active<<';'<<step_no<<';'<<tick<<';'
     <<hex<<ppc<<';'<<want<<';'<<got<<dec<<';'<<unsigned(stock)<<';'<<effective<<';'<<view_mode()<<'\n';
 return u8(effective);
}
static void view_end(u64 tick,u16 pc,u16 next){
 if(step_no!=TARGET_STEP)return;
 need(hits==1&&pc==TARGET_PC&&next==0x36f3&&tick==5516162,"one exact view operand and step retirement");
 if(treatment){
  need(view_live&&!view_removed,"exact one private interval is open");
  view_live=false;
  view_transition("RESTORE",tick,EFFECTIVE,ORIGINAL);
  view_removed=true;
 }
}
static void ad_access(u64 tick,u16 pc,u16 got,u8 prior,u8 value,bool write){
 if(active==1&&pc==0xa386&&got==0xad&&write){
  need(!ad_origin,"multiple A386 publications in first view window");
  ad_origin=ad_watch=true;
 }
 if(!ad_watch||!(got==0xad||(pc==0xe597&&got==0xaf)))return;
 ad_chain->line()<<dec<<ad_chain->rows<<';'<<step_no<<';'<<tick<<';'<<hex<<pc<<';'<<got<<dec
                 <<';'<<(write?'W':'R')<<';'<<unsigned(prior)<<';'<<unsigned(value)<<'\n';
 if(pc==0xe597&&got==0xad&&!write)ad_compare_this=true;
}
static void finish_ad_step(const State& before,const mcs96_device& c,u16 request,u64 tick,unsigned flags){
 if(!ad_compare_this&&!ad_extra)return;
 need(in_opcode&&fetched_pc==c.PPC,"AD follow-up opcode identity");
 ad_steps->line()<<dec<<ad_steps->rows<<';'<<step_no<<';'<<tick<<';'<<c.cycles<<';'
   <<hex<<request<<';'<<fetched_pc<<';'<<c.PC<<dec<<';'<<before[AD]<<';'<<before[AF]<<';'<<flags<<';'
   <<unsigned(c.mem[0xad])<<';'<<unsigned(c.mem[0xaf])<<';'<<c.PSW<<'\n';
 if(ad_compare_this){ad_compare_this=false;ad_extra=3;ad_watch=false;}
 else --ad_extra;
}
