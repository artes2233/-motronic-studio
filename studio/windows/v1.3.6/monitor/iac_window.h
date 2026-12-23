#pragma once
#include <array>
#include <cstdint>

namespace iac_trace {
using Tick=std::uint64_t;
enum Cause:unsigned { CAM=0,DIRECT=1,RESET=2 };
struct Channel { Tick high=0; bool initial=false,final=false; std::array<Tick,2> rises{},falls{}; };
struct Window {
 std::array<Channel,2> channels{}; Tick start=0,last=0; unsigned level=0; bool active=false,valid=false;
 constexpr void begin(Tick at,unsigned ios0){
  channels={};start=last=at;level=ios0&12u;active=valid=true;
  for(unsigned i=0;i<2;++i)channels[i].initial=(level&(4u<<i))!=0;
 }
 constexpr bool advance(Tick at){
  if(!valid||at<last){valid=false;return false;}
  for(unsigned i=0;i<2;++i)if(level&(4u<<i))channels[i].high+=at-last;
  last=at;return true;
 }
 constexpr void observe(Tick at,unsigned before,unsigned after,unsigned cause){
  if(!active)return;
  before&=12u;after&=12u;
  if(cause>DIRECT||before!=level){valid=false;return;}
  if(!advance(at))return;
  for(unsigned i=0;i<2;++i){unsigned bit=4u<<i;if((before^after)&bit){if(after&bit)++channels[i].rises[cause];else ++channels[i].falls[cause];}}
  level=after;
 }
 constexpr bool finish(Tick at,unsigned ios0){
  if(!active)return false;
  active=false;
  if(at<=start||(ios0&12u)!=level){valid=false;return false;}
  if(!advance(at))return false;
  for(unsigned i=0;i<2;++i)channels[i].final=(level&(4u<<i))!=0;
  return true;
 }
};
}
