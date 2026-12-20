// VM56: 1 state = 2 oscillator clocks. Slot order and simultaneous priorities
// are model choices, not measurements. Compare the coming value, act on increment.
u64 scan_at=2, next_t1=16, reset_due=0, last_edge=0, busy_at=0;
unsigned scan_slot=0, overwritten=0, short_edges=0, short_hsi=0;
bool edge_seen=false,reset_pin=false,tx_wait=false,ti_raised=false;
u8 tx_latch=0;u16 last_hso=0,t1=0,adc_sample=0;
u64 ti_at=0;
std::array<u64,4> pin_time{};
u8 seen_pin=0;
void cold(){
 scan_at=cycles+2;next_t1=cycles+16;scan_slot=0;t1=0;reset_due=busy_at=0;
 edge_seen=false;seen_pin=0;last_hso=0;tx_wait=ti_raised=false;
}
void commit(u16 t){
 last_hso=t;if(holding_valid)overwritten++;
 holding={hcmd,t,0,0};holding_valid=true;
}
void reset_t2(){reset_due=next_t1;}
void start_adc(){
 adc_sample=((analog[adcmd&7]&1023)<<6)|(adcmd&7);
 busy_at=cycles+16;adc_deadline=cycles+((ioc2&16)?182:316);
}
void promote(unsigned slot){
 if(!holding_valid)return;
 holding.slot=slot;cam.push_back(holding);holding_valid=false;
}
void scan(){
 unsigned slot=scan_slot;scan_slot=(slot+1)&7;
 for(auto &e:cam)if(e.slot==slot){
  u16 next=(e.cmd&64)?u16(t2count+(((ioc2&2)&&t2down)?-1:1)):u16(t1+1);
  e.at=(e.time==next);return;
 }
 promote(slot);
}
void fire(bool second,u16 value){
 unsigned set=0,clear=0;
 for(size_t i=0;i<cam.size();){
  auto &e=cam[i];
  if(bool(e.cmd&64)!=second){++i;continue;}
  bool hit=e.at&&e.time==value;e.at=0;
  if(!hit){++i;continue;}
  u8 cmd=e.cmd;unsigned a=cmd&15;
  if((ioc2&64)&&(cmd&128))++i;else cam.erase(cam.begin()+i);
  if(a<8){
   unsigned mask=a<6?1u<<a:a==6?3:12;
   if(cmd&32)set|=mask;else clear|=mask;
  }else if(a<=11)ios1|=1u<<(a&3);
  else if(a==14){ios2|=64;reset_t2();}
  else if(a==15){ios2|=128;start_adc();}
  if(cmd&16)pending_irq|=a>=8?32:8;
 }
 unsigned changed=set^clear;
 ios2|=changed;ios0=(ios0&~changed)|(set&~clear);
}
void t2edge(){
 if(edge_seen&&cycles-last_edge<((ioc2&1)?2u:16u)){++short_edges;return;}
 edge_seen=true;last_edge=cycles;
 u16 old=t2count;t2count+=((ioc2&2)&&t2down)?-1:1;
 if(((old^t2count)&0x8000)&&((ioc2&32)?(old==0x7fff||t2count==0x7fff):(old==0xffff||t2count==0xffff))){
  ios1|=16;pending1|=16;if(ioc1&8)pending_irq|=1;
 }
 fire(true,t2count);check_irq();
}
void t2clk(bool state){if(state!=t2clk_level&&!(ioc0&128))t2edge();t2clk_level=state;}
void t2rst(bool state){if(state&&!reset_pin&&(ioc0&40)==8)reset_t2();reset_pin=state;}
void hsi_pin(unsigned pin,bool state){
 assert(pin<4);hsi_service();capture(pin,state);
 if(pin==1&&(ioc0&128)&&state!=bool(hsi&8))t2edge();
 if(pin==0&&state&&!(hsi&2)){if(ioc1&2)pending_irq|=16;if((ioc0&40)==40)reset_t2();}
 unsigned mask=2u<<(pin*2);hsi=state?hsi|mask:hsi&~mask;check_irq();
}
void hsi0(bool state){hsi_pin(0,state);}
void start_tx(u8 v){
 tx=v;busy=true;ti_raised=false;
 auto bit=u64((baud&32767)+1)*((con&3)?uart_factor:2);
 auto bits=(con&3)==0?8:(con&3)==1?10:11;
 deadline=cycles+bits*bit;ti_at=(con&3)?deadline-bit:deadline;
}
void (*inject)(mcs96_device&,void*)=nullptr;void *context=nullptr;
void events(){
 const auto end=cycles;
 while(scan_at<=end){
  cycles=scan_at;scan_at+=2;
  if(holding_valid||!cam.empty())scan();else scan_slot=(scan_slot+1)&7;
  if(cycles==next_t1){
   next_t1+=16;
   if(++t1==0){ios1|=32;if(ioc1&4)pending_irq|=1;}
   bool reset=reset_due&&cycles>=reset_due;
   fire(false,t1);
   if(reset||reset_due==cycles){if(reset_due==cycles)reset_due=0;t2count=0;timer2_base=cycles;fire(true,0);}
  }
  if(inject)inject(*this,context);
  if(busy_at&&cycles>=busy_at){busy_at=0;adc_result|=8;}
  if(adc_deadline&&cycles>=adc_deadline){adc_deadline=0;adc_result=adc_sample;pending_irq|=2;}
  if(!hsi_valid&&!captures.empty()&&cycles>=hsi_due)hsi_service();
  if(busy&&!ti_raised&&cycles>=ti_at){ti_raised=true;status|=32;pending1|=1;pending_irq|=64;}
  if(busy&&cycles>=deadline){
   busy=false;output.push_back(tx);if(echo&&(con&8))receive(tx);
   if(tx_wait){tx_wait=false;start_tx(tx_latch);}
  }
 }
 cycles=end;last_tick=end;check_irq();
}
