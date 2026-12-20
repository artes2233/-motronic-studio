#include <algorithm>
#include <cstdint>
#include <vector>
#include <fstream>
#include <iostream>
#include <functional>
#include <string>
#include <sstream>
#include <cassert>
using u8=uint8_t;using u16=uint16_t;using u64=uint64_t;
#include "native_client.inc"
struct Block{u64 t;unsigned addr;std::vector<u8> data;};
std::vector<Block> load(const char* path){std::ifstream f(path);std::string s;getline(f,s);std::vector<Block> out;while(getline(f,s)){std::replace(s.begin(),s.end(),';',' ');std::istringstream in(s);u64 t;unsigned a,v;in>>t>>std::hex>>a>>v;assert(in);if(out.empty()||out.back().t!=t)out.push_back({t,a,{}});auto& b=out.back();assert(a==b.addr+b.data.size());b.data.push_back(v);}return out;}
void feed(ExternalClient& c,u64 t,const std::vector<u8>& b){for(auto v:b)c.input(t++,v);}
void boot(ExternalClient& c){c.send=[](u64,u8,bool){};c.setup_snapshot(0x4000,0x6000);feed(c,0,{0x55,0,0x81});feed(c,100,{0x0d,1,0xf6,0x35,0x30,0x34,0x30,0x30,0x32,0x31,0x36,0x32,0x30,3});assert(c.phase==ExternalClient::REQACK);}
void response(ExternalClient& c,const Block& b,unsigned seq){auto req=c.request;for(unsigned i=0;i+1<req.size();i++)c.input(b.t-100+i,u8(~req[i]));assert(c.phase==ExternalClient::ANSWER);std::vector<u8> frame{u8(b.data.size()+3),u8(seq),0xfd};frame.insert(frame.end(),b.data.begin(),b.data.end());frame.push_back(3);feed(c,b.t,frame);}
int main(int argc,char**argv){assert(argc==4);for(int j=1;j<argc;j++){auto blocks=load(argv[j]);assert(blocks.size()==339);for(bool inject:{false,true}){ExternalClient c;boot(c);unsigned pos=0,wrong=0,seen=0;c.seed_callback=[&](u64,u16 a,u8 v){auto& b=blocks[pos];assert(a==b.addr+seen);wrong+=v!=b.data[seen++];};for(pos=0;pos<blocks.size();pos++){seen=0;auto b=blocks[pos];if(inject&&pos==128){assert(b.data.size()==blocks[0].data.size());b.data=blocks[0].data;}response(c,b,(3+2*pos)&255);assert(c.phase!=ExternalClient::FAILED);assert(seen==blocks[pos].data.size());}assert(c.phase==ExternalClient::DONE&&c.snap_bytes==8121);if(inject)assert(wrong>0);else assert(wrong==0);std::cout<<argv[j]<<" stale_at_wrap="<<inject<<" blocks="<<c.snap_blocks<<" bytes="<<c.snap_bytes<<" mismatches="<<wrong<<"\n";}}}
