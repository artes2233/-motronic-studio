#include <array>
#include <vector>
#include <cstdint>
#include <cassert>
#include <iostream>
#include <fstream>
#include <sstream>
#include <string>
using u8=uint8_t;using u16=uint16_t;using u64=uint64_t;
#include "shadow_model.inc"
#include "epoch_shadow.inc"
struct Block{u64 time;u16 address;std::vector<u8> bytes;};
std::vector<Block> read_blocks(const char* p){std::ifstream f(p);assert(f);std::string line;std::getline(f,line);std::vector<Block> b;while(std::getline(f,line)){std::istringstream s(line);std::string a,c,v;assert(std::getline(s,a,';')&&std::getline(s,c,';')&&std::getline(s,v));u64 t=std::stoull(a);u16 addr=std::stoul(c,nullptr,16);u8 val=std::stoul(v,nullptr,16);if(b.empty()||b.back().time!=t)b.push_back({t,addr,{}});assert(addr==b.back().address+b.back().bytes.size());b.back().bytes.push_back(val);}return b;}
int main(int argc,char** argv){assert(argc==4);unsigned ncases=0;
for(int k=1;k<argc;++k){auto blocks=read_blocks(argv[k]);assert(blocks.size()==339);unsigned n=0,old_wrong=0,guard_rejected=0,duplicates=0,write_priority=0;EpochShadow good;Shadow old;
assert(good.restart(true,0));
// Positive replay: every recorded native payload, without synthetic writes.
for(auto& b:blocks){EpochShadow::Ticket q;assert(good.request(b.time-1,b.address,b.bytes.size(),q));assert(good.response(b.time,q,b.bytes));for(unsigned i=0;i<b.bytes.size();++i){old.seed(b.time,b.address+i,b.bytes[i]);auto c=good.shadow.cells[b.address+i-0x4000];assert(c.known&&c.v==b.bytes[i]&&!c.write);n++;}assert(!good.response(b.time,q,b.bytes));duplicates++;}
for(unsigned i=0;i<8192;++i){auto a=old.cells[i],b=good.shadow.cells[i];assert(a.known==b.known&&a.v==b.v&&a.write==b.write&&a.ts==b.ts);}assert(n==8121);
// Each block: delay a response across known loss/restart, while a new request is pending.
// Change true values in the synthetic new epoch, but do not disclose them to shadow.
for(auto& b:blocks){EpochShadow::Ticket q,newq;assert(good.restart(true,0));assert(good.request(1,b.address,b.bytes.size(),q));good.invalidate();assert(good.restart(true,2));assert(good.request(3,b.address,b.bytes.size(),newq));old.restart();auto newbytes=b.bytes;for(unsigned i=0;i<b.bytes.size();++i){newbytes[i]^=0xff;old.seed(4,b.address+i,b.bytes[i]);assert(old.cells[b.address+i-0x4000].known&&old.cells[b.address+i-0x4000].v!=newbytes[i]);old_wrong++;}assert(!good.response(4,q,b.bytes));guard_rejected++;for(auto c:good.shadow.cells)assert(!c.known);assert(good.write(5,b.address,0x5a));assert(good.response(6,newq,newbytes));for(unsigned i=0;i<b.bytes.size();++i){auto c=good.shadow.cells[b.address+i-0x4000];assert(c.known&&c.v==(i?newbytes[i]:0x5a));}write_priority++;ncases++;}
std::cout<<argv[k]<<" blocks="<<blocks.size()<<" bytes="<<n<<" stale_baseline_bytes="<<old_wrong<<" stale_guard_blocks_rejected="<<guard_rejected<<" duplicate_blocks_rejected="<<duplicates<<" new_write_priority="<<write_priority<<"\n";
}
EpochShadow s;EpochShadow::Ticket q;assert(!s.restart(false,0));assert(!s.request(0,0x4000,1,q));assert(s.restart(true,0));assert(!s.request(1,0x4671,2,q));assert(!s.request(1,0x6000,1,q));assert(!s.request(1,0x4000,25,q));assert(s.request(2,0x4000,1,q));assert(!s.request(3,0x4001,1,q));assert(!s.response(4,q,{}));assert(!s.live);assert(s.restart(true,10));assert(s.write(11,0x4000,0));assert(!s.write(10,0x4000,1));assert(!s.live);assert(s.restart(true,12));assert(!s.write(13,0x6040,0));assert(!s.live);for(auto c:s.shadow.cells)assert(!c.known);
std::cout<<"PASS "<<ncases<<" cross-epoch cases; malformed length, unsafe range, duplicate, ordering, explicit transport isolation negative controls PASS\n";
}
