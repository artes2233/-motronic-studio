void online_tests(){
 using CPU=mcs96_device;
 auto load=[](CPU& c){
  std::ifstream f("input4.bin",std::ios::binary);f.read((char*)c.mem.data()+32768,32768);assert(f.gcount()==32768);
  c.device_reset();c.reg_w16(24,0x100);c.reg_w16(0x6e,0xf8ce);
 };
 for(unsigned mirror:{0xfff,0x1fff}){
  CPU c;load(c);c.mirror=mirror;c.PC=0xf9a0;
  run(c,0xfa39,30000);
  assert(c.mem[0x4801]==(mirror==0x1fff));
  assert(c.any_r16(0x4f9c)==0);
  if(mirror==0xfff)continue;
  assert(std::equal(c.mem.begin()+0xea00,c.mem.begin()+0xf99c,c.mem.begin()+0x5000));
  assert(c.reg_r16(0x6c)==0x51fc&&c.reg_r16(0x6e)==0xf8ce);
 }
 puts("Full Online F9A0: mirror 4/8 KiB, 3996 bytes, RW6E unchanged PASS");
 {CPU c;load(c);c.echo=false;c.con=9;c.baud=0x8009;
   auto request=[&](std::vector<u8> req){
    for(auto x:req){c.mem[0x480b]=0;c.receive(x);poll(c);advance_vm(c,1800);}
   };
   assert(c.mem[0xfaf5]==0xb3);
   c.mem[0x480a]=0;c.mem[0x5000]=41;
   request({87,0,80,17,22});assert(c.mem[0x5000]==41&&c.mem[0x480a]==0);
   request({67,1,0,66});assert(!c.mem[0x4801]&&c.mem[0x480a]==0);
   c.mem[0x480a]=66;request({67,1,0,0});assert(c.mem[0x4801]==1);
   c.mem[0x480a]=0;
   for(u8 op:{66,82}){request({op});assert(c.mem[0x4806]==0);}
   puts("Original FAF5: stale W and C data reproduced. B/R ignored at idle");
   c.mem[0xfaf5]=0xc7; // isolate hypothesis in VM only
   for(unsigned addr:{0x3fff,0x4000,0x5000,0x5fff,0x6000}){
    const auto lo=u8(addr),hi=u8(addr>>8);auto before=c.mem[addr];
    request({87,lo,hi,17,u8(87^lo^hi^17)});
    assert(c.mem[addr]==((addr>=0x4000&&addr<=0x5fff)?17:before));
    auto after=c.mem[addr];request({87,lo,hi,18,u8(86^lo^hi^18)});assert(c.mem[addr]==after);
   }
   request({67,2,0,65});assert(c.reg_r16(0x6c)==0xebfc&&c.mem[0x4801]==0);
   request({67,1,0,66});assert(c.reg_r16(0x6c)==0x51fc&&c.mem[0x4801]==1);
   puts("VM-only control FAF5 C7: W limits/XOR and C1/2 PASS");
 }
 for(unsigned ram:{0,1}){
  CPU c;load(c);
  std::copy_n(c.mem.begin()+0xea00,3996,c.mem.begin()+0x5000);
  c.PC=ram?0xfb72:0xfb8d;
  run(c,0xfbf5,32);
  u16 base=ram?0x51fa:0xebfa;
  assert(c.reg_r16(0x6c)==base+2);
  unsigned diff=0;
  for(int fix:{0,1}){
   c.reg_w16(0x6c,base+(fix?0:2));
   for(unsigned i=0;i<256;i++){
    c.adc_result=i<<8;c.PC=0xdabb;c.reg_w8(0x44,0);run(c,0xdacc,20);
    u16 got=c.reg_r16(0x46);
    assert(got==c.any_r16(base+2+2*i+(fix?0:2)));
    if(!fix)diff+=got!=c.any_r16(base+2+2*i);
    if(i==255)printf("RAM=%u corrected=%d adc=255 value=%u changed_indices=%u\n",ram,fix,got,diff);
   }
  }
 }
}

