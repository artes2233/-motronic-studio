static void advance_vm(mcs96_device &c,u64 elapsed){c.cycles+=elapsed;c.tick();}
static void timing_tests(){
 using CPU=mcs96_device;
 for(unsigned phase=0;phase<8;phase++){
  CPU c;c.device_reset();advance_vm(c,2*phase);
  c.hcmd=32;c.commit(3);
  assert(c.holding_valid&&c.cam.empty());
  advance_vm(c,2);assert(!c.holding_valid&&c.cam.size()==1);
  advance_vm(c,46-c.cycles);assert(c.ios0==0);advance_vm(c,2);assert(c.ios0==1&&c.cam.empty());
  c.hcmd=33;c.commit(6);c.hcmd=34;c.commit(6);assert(c.overwritten==1);
  advance_vm(c,48);assert(c.ios0==5);
  c.hcmd=35;c.commit(10);advance_vm(c,16);c.hcmd=3;c.commit(10);
  advance_vm(c,48);assert(c.ios0==5);
 }
 for(unsigned slot=0;slot<8;slot++){
  CPU c;c.device_reset();c.ioc2=1;c.cam.push_back({72,1,0,slot});
  advance_vm(c,2);c.t2edge();assert(bool(c.ios1&1)==(slot==0));
  CPU b;b.device_reset();b.cam.push_back({72,1,0,slot});advance_vm(b,16);b.t2edge();assert(b.ios1&1);
 }
 puts("CAM scan, overwrite, opposite commands, fast misses: 8 phases PASS");
 for(unsigned f=0;f<2;f++)for(unsigned dt=0;dt<=20;dt+=2){
  CPU c;c.device_reset();c.ioc2=f;c.t2clk(true);advance_vm(c,dt);c.t2clk(false);
  assert(c.t2count==1+(dt>=(f?2:16)));
  c.any_w16(12,666);u64 wait=c.next_t1-c.cycles;c.any_w8(21,2);
  assert(c.any_r16(12)==666);advance_vm(c,wait);assert(c.any_r16(12)==0);
  c.any_w16(12,88);c.any_w8(21,8);c.t2rst(true);advance_vm(c,16);assert(!c.t2count);
  c.any_w16(12,99);c.any_w8(21,40);c.ioc1=2;c.hsi0(true);assert(c.pending_irq&16);advance_vm(c,16);assert(!c.t2count);
 }
 puts("Timer2 spacing and three reset paths: 22 PASS");
 for(unsigned pres=0;pres<2;pres++)for(int ch=0;ch<8;ch++){
  CPU c;c.device_reset();c.ioc2=pres*16;c.analog[ch]=975;c.any_w8(2,8+ch);
  advance_vm(c,14);assert(!(c.adc_result&8));advance_vm(c,2);assert(c.adc_result&8);
  advance_vm(c,(pres?182:316)-18);assert(!(c.pending_irq&2));advance_vm(c,2);
  assert(c.pending_irq&2);assert(c.adc_result==975*64+ch);
  c.pending_irq=0;c.hcmd=31;c.commit(c.t1+3);advance_vm(c,48);
  assert(c.ios2&128);assert(c.pending_irq&32);advance_vm(c,316);assert(c.pending_irq&2);
 }
 puts("ADC 8 x 2, busy, IRQ, CAM trigger PASS");
 for(int mode=0;mode<4;mode++){
  CPU c;c.device_reset();c.any_w8(3,mode);c.any_w8(21,1);
  for(int j=1;j<=16;j++){advance_vm(c,32);c.hsi0(j&1);advance_vm(c,16);
   bool ok=mode==0?j==15:mode==1?j%2:mode==2?!(j%2):true;
   assert(c.hsi_valid==ok);if(ok){assert(c.any_r8(6)&1);c.any_r16(4);}
  }
 }
 {CPU c;c.device_reset();c.ioc0=5;c.hsi_mode=255;c.hsi0(true);c.hsi_pin(1,true);
  advance_vm(c,16);assert((c.any_r8(6)&5)==5);c.hsi0(false);assert(c.short_hsi==1);c.any_r16(4);
  c.hsi_div.fill(6);c.any_w8(3,0);for(int i:c.hsi_div)assert(!i);}
 puts("HSI modes, merged tags, spacing, divider reset PASS");
 for(unsigned v=0;v<65536;v+=257){
  CPU c;c.device_reset();c.any_w16(12,v);c.any_w16(4,v);c.any_w8(3,77);c.any_w8(6,31);c.any_w8(20,15);
  assert(c.any_r16(4)==v&&c.any_r8(3)==77);
  c.any_w16(2,v);c.any_w16(4,v);c.any_w16(10,v);c.any_w16(12,65535-v);
  c.any_w8(6,255);c.any_w8(7,v);c.any_w8(17,96);c.any_w8(21,255);c.any_w8(22,255);
  assert(c.pending_irq==0&&c.pending1==0&&c.any_r16(12)==65535-v);
  c.any_w8(20,0);
  assert(c.any_r16(10)==v&&c.any_r16(12)==v&&c.any_r16(2)==v&&c.any_r8(6)==85&&c.any_r16(4)==v);
  assert(c.any_r8(7)==(v&255)&&!c.busy&&(c.any_r8(17)&96)==96);
  assert((c.any_r8(21)&63)==63&&c.any_r8(22)==63&&!c.any_r8(22));
 }
 puts("WSR0/15 transfers 256 PASS");
 {CPU c;c.device_reset();c.con=9;c.echo=false;c.any_w8(7,42);c.any_w8(7,50);advance_vm(c,142);assert(!(c.status&32));
  advance_vm(c,2);assert(c.pending1&1);assert(c.pending_irq&64);advance_vm(c,176);
  assert(c.output.size()==2&&c.output[1]==50);c.receive(20);assert(c.pending1&2);c.receive(21);assert(c.status&4);}
 puts("UART queue, TI, RI, OE PASS");
}
