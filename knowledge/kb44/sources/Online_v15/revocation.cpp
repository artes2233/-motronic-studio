#include "core58.inc"
#include <set>
// VM-only instruction-boundary policy. No changes to CPU core or firmware image on disk.
enum class Mapping { unknown, four, verified_eight };
struct Gate {
 std::set<unsigned> allowed;
 Mapping mapping=Mapping::unknown;
 bool ready(const mcs96_device& c) const {return mapping==Mapping::verified_eight && c.mirror==0x1fff;}
 // VM-only revocation at an instruction boundary; no hardware detection.
 bool revoke(mcs96_device& c) const {
  if(ready(c)) return false;
  if(c.reg_r16(0x6c)==0x51fa || (c.any_r8(0x4801)&1)) {
   c.reg_w16(0x6c,0xebfa); c.any_w8(0x4801,c.any_r8(0x4801)&0xfe); return true;
  } return false;
 }
 bool intercept(mcs96_device& c) const {
  revoke(c);
  if(c.PC==0xfb44 && (!ready(c)||!allowed.count(c.reg_r16(0x20)))) {c.PC=0xfb47;return true;}
  if(c.PC==0xfb72 && !ready(c)) {c.PC=0xfbf5;return true;}
  return false;
 }
};
#include "tests.inc"
int main(){
 Gate g;std::ifstream f("candidate_addresses.txt");unsigned a;while(f>>std::hex>>a)g.allowed.insert(a);assert(g.allowed.size()==1565);
 std::array<u8,32768>b{};std::ifstream rom("input4.bin",std::ios::binary);rom.read((char*)b.data(),b.size());assert(rom.gcount()==32768);
 unsigned cases=0, revoked=0;
 // Test transition after each of the five bytes of W, or before first / after last byte.
 for(unsigned loss_at=0;loss_at<=5;loss_at++)for(unsigned loss=0;loss<3;loss++)for(unsigned bad=0;bad<2;bad++)for(unsigned allowed=0;allowed<2;allowed++){
  mcs96_device c;std::copy(b.begin(),b.end(),c.mem.begin()+0x8000);c.device_reset();c.mirror=0x1fff;c.echo=false;c.con=9;c.baud=0x8009;c.mem[0xfaf5]=0xc7;c.mem[0xfb7b]=0xfa;c.mem[0xfb96]=0xfa;
  g.mapping=Mapping::verified_eight;c.reg_w16(0x6c,0xebfa);c.mem[0x4801]=0;
  auto feed=[&](u8 x){c.mem[0x480b]=0;c.receive(x);c.PC=0xfa74;c.inst_state=0x200;c.reg_w16(0x18,0x47f0);unsigned n=0;while(c.PC!=0xbd31&&n++<500){if(!g.intercept(c))step(c);}assert(c.PC==0xbd31);assert(c.reg_r16(0x18)==0x47f0);advance_vm(c,1800);};
  for(u8 x:std::vector<u8>{67,1,0,66})feed(x);
  assert(c.reg_r16(0x6c)==0x51fa && c.mem[0x4801]==1);
  unsigned addr=allowed?*g.allowed.begin():0x4000;unsigned alias=0x4000+((addr-0x4000)&0xfff);u8 before=c.mem[addr], low=c.mem[alias], val=before^255;
  std::vector<u8> req{87,u8(addr),u8(addr>>8),val,u8(87^u8(addr)^u8(addr>>8)^val^bad)};
  auto lose=[&](){if(loss==0)g.mapping=Mapping::unknown;else if(loss==1)g.mapping=Mapping::four;else c.mirror=0xfff; assert(g.revoke(c));revoked++;assert(!g.revoke(c));assert(c.reg_r16(0x6c)==0xebfa && !(c.any_r8(0x4801)&1));};
  for(unsigned i=0;i<=5;i++){if(i==loss_at)lose();if(i<5)feed(req[i]);}
  bool committed=loss_at==5&&!bad&&allowed;assert(c.mem[addr]==(committed?val:before));if(alias!=addr)assert(c.mem[alias]==low);
  // Later permission recovery must not automatically activate RAM.
  g.mapping=Mapping::verified_eight;c.mirror=0x1fff;assert(!g.revoke(c));assert(c.reg_r16(0x6c)==0xebfa&&!(c.mem[0x4801]&1));cases++;
 }
 printf("UART W permission-loss sequences: %u PASS; revocations %u; no automatic reactivation PASS\n",cases,revoked);
}
