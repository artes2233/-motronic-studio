
// A separate finite B25 lab profile; never link this into an existing worker.
// An idle calendar is distinct from the per-octet transport deadline.
static_assert(PLAN_READS==4 || PLAN_READS==96);
static constexpr u64 gap_model=5200000, max_clock=(PLAN_READS==4?140000000:640000000);
static constexpr u64 first_byte_timeout=19000000, close_cap=2000000, link_delay=3200;
static constexpr unsigned max_wire=(PLAN_READS==4?100:1300);
static unsigned stores=0;
static bool uart_bad=false;
static void vm_uart(u64 t,u16 pc,u8 addr,u8 val,u8 con,u16 baud,bool busy,u64 deadline){
 if(addr==7){
  if(busy||(con&3)!=1||stores>=max_wire){uart_bad=true;return;}
  frame={t,16ull*((baud&32767)+1),0,val,true};
  if(frame.bit!=320){uart_bad=true;return;}
  cout<<"SBUF_STORE,"<<stores++<<','<<t<<','<<unsigned(pc)<<','<<unsigned(val)<<','<<frame.bit<<'\n';
 }
 if(addr==0x11&&busy&&frame.valid&&(con&3)!=(val&3)){
  if((con&3)!=1||(val&3)!=3){uart_bad=true;return;}
  frame.cut=t;
 }
}
struct BoundedInput {
 struct Packet {u64 at;u8 b;};
 array<Packet,max_wire> data{};
 unsigned issued=0, done=0, got=0, dropped=0, pos=0, mode=0;
 bool drop=false,rb=false;u8 acc=0;
 static constexpr u64 bit=320;
 bool local_octet(u64 at,u8 b){
  if(issued>=data.size()||(issued>0&&at<data[issued-1].at+11*bit))return false;
  data[issued]={at,b};
  cout<<"VIRTUAL_RX_SCHEDULE,"<<issued<<','<<at<<','<<unsigned(b)<<'\n';++issued;
  return true;
 }
 static bool level(const Packet& a,u64 t){
  if(t<a.at)return true;
  const auto i=(t-a.at)/bit;
  if(i==0||i==9)return false;
  if(i<=8)return (a.b>>(i-1))&1;
  return true;
 }
 void advance(mcs96_device& d){
  while(done<issued){
   const auto& a=data[done];
   const u64 t=a.at+pos*bit+(pos==0?0:bit/2);
   if(d.cycles<t)return;
   if(pos==0){mode=d.con&3;drop=!(d.con&8)||mode!=3;acc=0;rb=false;}
   else if((d.con&3)!=mode||!(d.con&8))drop=true;
   if(pos>=1&&pos<=8)acc|=level(a,t)<<(pos-1);
   if(pos==9){rb=level(a,t);if(!drop){
    d.receive9(acc,rb);++got;
    cout<<"VIRTUAL_RX_DELIVERED,"<<done<<','<<d.cycles<<','<<unsigned(acc)<<','<<unsigned(rb)<<'\n';
   }}
   if(pos==10){if(drop)++dropped;
    cout<<"VIRTUAL_RX_STOP,"<<done<<','<<d.cycles<<','<<unsigned(drop)<<','<<unsigned(level(a,t))<<'\n';
    ++done;pos=0;
   }else ++pos;
  }
 }
};
static vector<u8> fixed_input(const char* file,size_t size){
 ifstream f(file,ios::binary|ios::ate);
 if(!f||f.tellg()!=streamoff(size))throw runtime_error("EXACT_PROFILE_FILE_SIZE");
 vector<u8> result(size);f.seekg(0);
 if(!f.read(reinterpret_cast<char*>(result.data()),result.size()))throw runtime_error("EXACT_PROFILE_INPUT");
 return result;
}
static bool private_controller_record(int& kind,int& value,u64& deadline){
 string s;char b;
 // Bounded internal pipe record; no CLI commands and no external input.
 while(cin.get(b)&&b!='\n'){
  if(s.size()>=42||(!isdigit(static_cast<unsigned char>(b))&&b!='-'&&b!=' '))return false;
  s+=b;
 }
 if(!cin||s.empty())return false;
 istringstream is(s);string extra;
 return bool(is>>kind>>value>>deadline)&&!(is>>extra);
}
int main(int argc,char**){
 if(argc!=1)return 2;
 auto rom=fixed_input("/case/rom.bin",32768),mask=fixed_input("/case/mask.bin",8192);
 mcs96_device c;
 copy(rom.begin(),rom.end(),c.mem.begin()+32768);copy(mask.begin(),mask.end(),c.mem.begin()+8192);
 c.device_reset();c.echo=false;c.serial_observer=vm_uart;c.mux_enabled=true;c.external_p23=1;c.board.configure(32);
 for(unsigned n=0;n<initial_adc.size();++n)c.analog[n]=initial_adc[n];
 ModelCrank crank;BoundedInput irx;
 unsigned wake=0,plant=0,wire_count=0,opened=0,issued_slots=0;
 u64 model_deadline=0,id_tick=0,slot_due=0,last_store=0,retired=0;
 bool close_sent=false,close_entered=false;
 auto end=[&](const char* why,int result){
  bool immutable=equal(rom.begin(),rom.end(),c.mem.begin()+32768)&&equal(mask.begin(),mask.end(),c.mem.begin()+8192);
  cout<<"END,"<<why<<','<<c.cycles<<','<<retired<<','<<wire_count<<','<<stores<<','<<issued_slots<<','
      <<irx.issued<<','<<irx.got<<','<<irx.done<<','<<irx.dropped<<','<<c.resets<<','<<c.wd_resets<<','
      <<c.capture_drops<<','<<c.overruns<<','<<c.collisions<<','<<unsigned(immutable)<<endl;
  return immutable?result:8;
 };
 function<void(mcs96_device&)> feed=[&](mcs96_device& d){
  while(wake<wake_ledger.size()&&wake_ledger[wake].tick<=d.cycles){
   auto e=wake_ledger[wake];d.input_bus[0x40]=e.level+1;
   cout<<"WAKE_APPLIED,"<<wake<<','<<e.tick<<','<<d.cycles<<','<<e.level<<','<<unsigned(d.mem[0xcd])<<'\n';
   if(wake==1)model_deadline=d.cycles+first_byte_timeout;
   ++wake;
  }
  while(plant<plant_ledger.size()&&plant_ledger[plant].tick<=d.cycles){
   auto e=plant_ledger[plant];d.analog[0]=e.raw[0];d.analog[2]=e.raw[1];d.analog[3]=e.raw[2];
   d.analog[6]=e.raw[3];d.mux_analog[0]=e.raw[4];d.mux_analog[1]=e.raw[5];crank.set(d,e.rpm);
   crank.relative_phase_active=true;crank.phase_present=true;
   cout<<"PLANT_APPLIED,"<<plant<<','<<e.tick<<','<<d.cycles<<','<<e.rpm<<','<<crank.half;
   for(auto v:e.raw)cout<<','<<v;cout<<'\n';++plant;
  }
  crank.advance(d);irx.advance(d);
 };
 c.inject=[](mcs96_device& d,void* fn){(*static_cast<function<void(mcs96_device&)>*>(fn))(d);};c.context=&feed;
 cout<<"BEGIN,0,"<<unsigned(c.PC)<<','<<PLAN_READS<<','<<max_clock<<endl;feed(c);
 for(;retired<52000000&&c.cycles<max_clock;){
  step(c);++retired;c.board.advance(c.cycles);
  if(c.resets||c.wd_resets||c.capture_drops||c.overruns||c.collisions||irx.dropped)return end("NATIVE_VM_FAULT",3);
  if(uart_bad)return end("UNEXPECTED_VIRTUAL_UART_MODE_OR_BIT_TIME",6);
  if(model_deadline&&c.cycles>=model_deadline)return end("PROTOCOL_DEADLINE_EXPIRED",6);
  if(close_sent&&c.PPC==0x26ad&&!close_entered){
   close_entered=true;cout<<"NATIVE_CLOSE_PC,"<<c.cycles<<','<<unsigned(c.PPC)<<'\n';
  }
  if(close_entered&&c.PPC==0x26b0&&irx.got==irx.issued&&irx.done==irx.issued&&
     issued_slots==PLAN_READS&&opened==1&&plant==plant_ledger.size()){
   cout<<"NATIVE_CLOSE_PC,"<<c.cycles<<','<<unsigned(c.PPC)<<'\n';return end("NATIVE_CLOSED",0);
  }
  if(frame.valid&&frame.start!=last_store&&c.cycles>=frame.start+10*frame.bit){
   last_store=frame.start;const int v=decode8(frame);
   if(v<0||wire_count>=max_wire||wake!=wake_ledger.size())return end("UNQUALIFIED_ECU_OCTET",6);
   cout<<"WIRE,"<<wire_count++<<','<<c.cycles<<','<<v<<endl;
   if(slot_due||close_sent)return end("UNSOLICITED_WIRE_IN_IDLE_OR_AFTER_CLOSE",6);
   int mode,x;u64 dl;
   if(!private_controller_record(mode,x,dl))return end("PRIVATE_CONTROLLER_RECORD",6);
   if(mode==4)return end("CONTROLLER_REFUSED",6);
   if(mode==2){
    if(x!=-1||dl!=0||v!=3||issued_slots>=PLAN_READS||irx.done!=irx.issued)return end("IDLE_ARM_REFUSED",6);
    if(!opened){opened=1;id_tick=c.cycles;}
    slot_due=id_tick+gap_model*(issued_slots+1);
    if(slot_due<=c.cycles+link_delay||slot_due>=max_clock)return end("IDLE_SLOT_OUT_OF_PROFILE",6);
    model_deadline=0;
    cout<<"QUIET_READY_SLOT,"<<issued_slots<<','<<c.cycles<<','<<slot_due<<'\n';
   }else if(mode==3){
    if(x!=3||dl!=0||issued_slots!=PLAN_READS||!irx.local_octet(c.cycles+link_delay,u8(x)))return end("CLOSE_TOKEN_REFUSED",6);
    close_sent=true;model_deadline=c.cycles+close_cap;
   }else{
    if(!dl||dl<=c.cycles||dl>c.cycles+first_byte_timeout)return end("PRIVATE_DEADLINE_OUTSIDE_STOCK_TIMEOUT",6);
    model_deadline=dl;
    if(mode==1){
     if(x<0||x>255||!irx.local_octet(c.cycles+link_delay,u8(x)))return end("PRIVATE_OCTET_NOT_SCHEDULED",6);
    }else if(mode!=0||x!=-1)return end("PRIVATE_MODE_NOT_ALLOWED",6);
   }
  }
  if(slot_due&&c.cycles>=slot_due){
   if(c.cycles>slot_due+512)return end("PRIMARY_MODEL_SLOT_JITTER",6);
   cout<<"READ_OPPORTUNITY,"<<issued_slots<<','<<slot_due<<','<<c.cycles<<endl;
   slot_due=0;++issued_slots;
   int mode,x;u64 dl;
   if(!private_controller_record(mode,x,dl)||mode!=1||x<0||x>255||
      dl!=c.cycles+first_byte_timeout||!irx.local_octet(c.cycles+link_delay,u8(x)))
    return end("OPPORTUNITY_NOT_CONSUMED_BY_NAMED_PROFILE",6);
   model_deadline=dl;
  }
 }
 return end("FINITE_PROFILE_HORIZON",6);
}
