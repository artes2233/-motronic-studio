#include <algorithm>
#include <array>
#include <bitset>
#include <cassert>
#include <cstdint>
#include <deque>
#include <fstream>
#include <functional>
#include <iostream>
#include <sstream>
#include <vector>
using u8=uint8_t;using u16=uint16_t;using u64=uint64_t;
#include "native_client.inc"
#include "shadow_model.inc"
#include "epoch_shadow.inc"
#include "bridge.inc"
struct Block{u64 t;unsigned addr;std::vector<u8> data;};
std::vector<Block> load(const char* path){
 std::ifstream f(path);assert(f);std::string s;getline(f,s);std::vector<Block> out;
 while(getline(f,s)){std::replace(s.begin(),s.end(),';',' ');std::istringstream in(s);
  u64 t;unsigned a,v;in>>t>>std::hex>>a>>v;assert(in&&v<=255);
  if(out.empty()||out.back().t!=t)out.push_back({t,a,{}});
  auto& b=out.back();assert(a==b.addr+b.data.size());b.data.push_back(v);
 }return out;
}
void feed(Bridge& b,u64& t,const std::vector<u8>& data){
 for(auto v:data)assert(b.push({b.epochs.generation,++t,v}));
 b.drain();
}
void boot(Bridge& b,u64& t){feed(b,t,{0x55,0,0x81});feed(b,t,{0x0d,1,0xf6,0x35,0x30,0x34,0x30,0x30,0x32,0x31,0x36,0x32,0x30,3});assert(b.epochs.pending);}
void ack(Bridge& b,u64& t){
 auto req=b.client.request;std::vector<u8> a;
 for(unsigned i=0;i+1<req.size();++i)a.push_back(u8(~req[i]));
 feed(b,t,a);assert(b.client.phase==ExternalClient::ANSWER);
}
std::vector<u8> frame(const Block& b,u8 seq){
 std::vector<u8> f{u8(b.data.size()+3),seq,0xfd};
 f.insert(f.end(),b.data.begin(),b.data.end());f.push_back(3);return f;
}
unsigned known(const Bridge& b){unsigned n=0;for(auto c:b.epochs.shadow.cells)n+=c.known;return n;}
int main(int argc,char**argv){
 assert(argc==4);
 for(int i=1;i<argc;++i){
  auto a=load(argv[i]);assert(a.size()==339);
  Bridge b;u64 t=0;assert(b.start(true,t,0x4000,0x6000));boot(b,t);
  for(unsigned j=0;j<128;++j){
   assert(b.ticket.address==a[j].addr&&b.ticket.length==a[j].data.size());
   ack(b,t);if(j<127)assert(b.write(++t,a[j].addr,a[j].data[0]^0xff));
   auto f=frame(a[j],u8(3+2*j));std::vector<u8> prefix(f.begin(),f.end()-1);
   auto before=b.commits;feed(b,t,prefix);assert(b.commits==before);
   if(j==127){
    auto tx=b.transmits;feed(b,t,{f.back()});assert(b.transmits==tx);
   }else{
    feed(b,t,{f.back()});
    for(unsigned k=0;k<a[j].data.size();++k){
     auto c=b.epochs.shadow.cells[a[j].addr-0x4000+k];
     assert(c.known&&c.write==(k==0)&&c.v==u8(k?a[j].data[k]:a[j].data[0]^0xff));
    }
   }
  }
  assert(b.requests==128&&b.commits==128&&b.wraps==1&&known(b)==0&&!b.epochs.live);
  unsigned split_cases=0,rejected=0;
  auto stale=frame(a[0],3),fresh=frame(a[128],3);
  assert(stale.size()==28&&fresh.size()==28&&stale!=fresh);
  for(unsigned split=0;split<stale.size();++split){
   Bridge q;t=0;assert(q.start(true,t,a[0].addr,a[0].addr+24));boot(q,t);ack(q,t);
   feed(q,t,std::vector<u8>(stale.begin(),stale.begin()+split));
   assert(q.commits==0&&known(q)==0);
   auto old=q.epochs.generation;q.invalidate();
   assert(!q.start(false,++t,a[128].addr,a[128].addr+24));
   assert(q.start(true,++t,a[128].addr,a[128].addr+24));boot(q,t);ack(q,t);
   for(unsigned j=split;j<stale.size();++j){assert(!q.push({old,++t,stale[j]}));++rejected;}
   assert(known(q)==0&&q.commits==0);
   assert(q.write(++t,a[128].addr,fresh[3]^0xff));feed(q,t,fresh);
   assert(q.commits==1&&known(q)==24&&q.client.phase==ExternalClient::DONE);
   for(unsigned k=0;k<24;++k){auto c=q.epochs.shadow.cells[a[128].addr-0x4000+k];assert(c.known&&c.v==u8(k?a[128].data[k]:a[128].data[0]^0xff));}
   ++split_cases;
  }
  Bridge q;t=0;assert(q.start(true,t,a[0].addr,a[0].addr+24));boot(q,t);ack(q,t);
  assert(q.write(++t,a[0].addr,9));
  for(unsigned j=0;j<Bridge::capacity;++j)assert(q.push({q.epochs.generation,++t,0}));
  assert(!q.push({q.epochs.generation,++t,0}));q.drain();
  assert(!q.epochs.live&&known(q)==0&&q.commits==0);
  Bridge bad;t=0;assert(bad.start(true,t,a[0].addr,a[0].addr+24));boot(bad,t);ack(bad,t);
  assert(bad.write(++t,a[0].addr,9));auto malformed=stale;malformed.back()=4;feed(bad,t,malformed);
  assert(!bad.epochs.live&&known(bad)==0&&bad.commits==0);
  std::cout<<argv[i]<<" requests="<<b.requests<<" commits="<<b.commits<<" reuse_tx=0 split_cases="<<split_cases<<" stale_bytes_rejected="<<rejected<<" overflow=PASS bad_terminator=PASS\n";
 }
}
