#include "core58.inc"
#include "tests.inc"
int main(){
 std::ofstream stream("uart.bin",std::ios::binary);
 std::array<u8,32768>b{};std::ifstream f("input4.bin",std::ios::binary);f.read((char*)b.data(),b.size());assert(f.gcount()==b.size());
 unsigned table[]={0x4472,0x4473,0x457c,0x457d,0x44cc,0x44cd,0x44d8,0x44d9,0x4802,0xd2,0xcb,0xd4,0xd0,0xd5,0xc8,0xd9,0x44ea,0x44eb,0x4006,0xc2,0x4801};
 for(unsigned i=0;i<21;i++){unsigned a=0xfc75+2*i-0x8000;assert((b[a]|unsigned(b[a+1])<<8)==table[i]);}
 unsigned n=0;for(unsigned fix:{1}){unsigned mismatch=0;
 for(unsigned seed=0;seed<256;seed++){
  mcs96_device c;std::copy(b.begin(),b.end(),c.mem.begin()+0x8000);c.device_reset();c.echo=false;c.con=9;c.baud=0x8009;if(fix){assert(c.mem[0xfc14]==0x71&&c.mem[0xfc9f]==0xff);for(int a=0xfc9e;a>=0xfc71;a--)c.mem[a+1]=c.mem[a];c.mem[0xfc14]=0x72;}c.mem[0x4800]=0xa5;c.mem[0x4804]=0;c.status|=32;
  std::vector<u8> expected{0xaa,0x55};unsigned sum=0;
  for(unsigned i=0;i<21;i++){u8 v=seed+17*i;c.mem[table[i]]=v;expected.push_back(v);sum+=v;}expected.push_back(u8(sum));
  for(unsigned i=0;i<24;i++){poll(c);advance_vm(c,1800);}
  assert(c.output.size()==24 && c.output[0]==0xaa && c.output[1]==0x55);unsigned real_sum=0;for(unsigned i=2;i<23;i++)real_sum+=c.output[i];assert(u8(real_sum)==c.output[23]);mismatch+=c.output!=expected;if(fix&&c.output!=expected){printf("FAIL fixed seed=%u\n",seed);return 1;}
  assert(c.mem[0x4804]==0); stream.write((char*)c.output.data(),24); n++;
  if(seed==0||seed==170){printf("fix=%u seed=%u",fix,seed);for(auto x:c.output)printf(" %02x",x);puts("");}
 }
 printf("fix=%u 256 complete frames valid checksum, payload mismatches=%u\n",fix,mismatch);assert(mismatch==(fix?0:256));}printf("Actual p951 poll UART: %u frames, %u bytes PASS\n",n,n*24);
}
