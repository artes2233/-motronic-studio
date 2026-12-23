#pragma once
#include <array>
#include <cstdint>
#include <cstdio>

// Passive logical events for one completed input window, not actuator currents.
struct LogicalIoWindow {
 using Tick=std::uint64_t;
 static constexpr unsigned Limit=65535;
 Tick start=0,latest=0,ackObserved=0,ackDue=0,acceptedLatch=0,last6041Tick=0,lastHso0Tick=0;
 unsigned fuelAccepted=0,latchWrites=0,hso0Rise=0,hso0Fall=0,last6041Byte=0,lastHso0Timer=0,lastHso0Level=0;
 std::array<unsigned,5> lastFuel{};
 bool valid=true;
 void begin(Tick t){*this=LogicalIoWindow{};start=latest=t;}
 bool admit(Tick t,unsigned &count){if(t<start||count==Limit){valid=false;return false;}if(t>latest)latest=t;++count;return true;}
 void fuel(Tick observed,Tick due,Tick latch,const std::uint8_t *b){
  if(latch>due||due-latch!=32||due>observed||(fuelAccepted&&observed<ackObserved)){valid=false;return;}
  if(!admit(observed,fuelAccepted))return;
  ackObserved=observed;ackDue=due;acceptedLatch=latch;
  for(unsigned i=0;i<5;++i)lastFuel[i]=b[i];
 }
 void latch(Tick t,unsigned raw){
  if(raw>255||(latchWrites&&t<last6041Tick)){valid=false;return;}
  if(!admit(t,latchWrites))return;
  last6041Tick=t;last6041Byte=raw;
 }
 void hso(Tick t,unsigned timer,unsigned old,unsigned level){
  if((timer!=1&&timer!=2)||old>1||level>1||old==level||((hso0Rise||hso0Fall)&&t<lastHso0Tick)){valid=false;return;}
  if(!admit(t,level?hso0Rise:hso0Fall))return;
  lastHso0Tick=t;lastHso0Timer=timer;lastHso0Level=level;
 }
 bool emit(std::FILE *out,Tick slot,Tick end)const{
  if(!valid||end<=start||latest>end)return false;
  using U=unsigned long long;
  return std::fprintf(out,"J2 %llu %llu %llu %u %llu %llu %llu %u %u %u %u %u %u %llu %u %u %u %llu %u %u\n",
   U(slot),U(start),U(end),fuelAccepted,U(ackObserved),U(ackDue),U(acceptedLatch),lastFuel[0],lastFuel[1],lastFuel[2],lastFuel[3],lastFuel[4],latchWrites,
   U(last6041Tick),last6041Byte,hso0Rise,hso0Fall,U(lastHso0Tick),lastHso0Timer,lastHso0Level)>0;
 }
};
