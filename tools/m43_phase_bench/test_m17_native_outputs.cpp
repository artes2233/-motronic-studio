#include <array>
#include <deque>
#include <algorithm>
#include <cmath>
#include <cstdint>
#include <fstream>
#include <functional>
#include <iomanip>
#include <iostream>
#include <map>
#include <cassert>
#include <memory>
#include <stdexcept>
#include <cstdio>
#include <sstream>
#include <string>
#include <vector>
#include <cstdlib>
#include <cstring>
#include <optional>
using u8=uint8_t;using u16=uint16_t;using u32=uint32_t;using u64=uint64_t;
using namespace std;
static vector<u8> load_file(const string& path,size_t expect){
  ifstream f(path,ios::binary); if(!f)throw runtime_error("file");
  vector<u8> v((istreambuf_iterator<char>(f)),{});if(v.size()!=expect)throw runtime_error("size");return v;
}
static string to_hex(const vector<u8>& v){ostringstream s;for(auto b:v)s<<hex<<setw(2)<<setfill('0')<<unsigned(b);return s.str();}
#include "../worker12/plant_m50.inc"
#include "../worker12/commands.inc"
#include "../worker12/m17.inc"
struct PulseObs{
 optional<u64> low;
 bool starterAtLow=false;
 vector<pair<u64,u64>> crank,all;
 void edge(bool high,u64 now,bool starter){
   if(!high){low=now;starterAtLow=starter;return;}
   if(!low)return;
   if(now>*low){all.emplace_back(*low,now);if(starterAtLow&&starter)crank.emplace_back(*low,now);}
   low.reset();
 }
};
int main(int argc,char**argv){
 if(argc!=4)return 2;
 const string what=string(argv[3])+",42c0,5fe0,4700,4bb0,17h";
 auto owner=make_unique<f17::Owner>();auto &o=*owner;auto&p=o.plant;
 o.init(argv[1],"",argv[2],what);
 // Exactly the same normal stock flow calibration probe in f17::run.
 auto probe=make_unique<f17::Owner>();auto&q=*probe;q.init(argv[1],"",argv[2],what);
 q.c.adc={140,197,185,65,120,95,0,1};q.crankRpm=200;q.plant.tpsPct=30;q.upto(1500000);q.crankRpm=3000;q.upto(3000000);
 o.flowPerGs=q.flow[140]/max<double>(1,q.c.ram[0x40])/3000*o.engine.load*60.0/(2*o.engine.litres/4*f17::Air);
 p.ectC=85;for(int i=0;i<25;++i)o.run_slot();
 assert(o.resets==0);
 const auto start=o.c.now;array<PulseObs,8> obs{};auto existing=o.c.onPin;
 // Preserve real feedback/plant consumption; only duplicate pin events.
 o.c.onPin=[&](int pin,bool high){existing(pin,high); obs[pin].edge(high,o.c.now,p.crankSeconds>0);};
 p.start_engine();
 for(int i=0;i<150;++i)o.run_slot();
 assert(o.resets==0&&p.rpm>500);
 for(int pin:{2,3,5}){
   auto& a=obs[pin];assert(!a.all.empty()&&!a.crank.empty());
   auto c=a.crank.front(),f=a.all.front();
   cout<<argv[3]<<" P1."<<pin<<" starter_complete_pulses="<<a.crank.size()
       <<" first_starter_fall_us="<<c.first-start<<" first_starter_rise_us="<<c.second-start
       <<" first_starter_width_us="<<c.second-c.first<<" total_complete_pulses="<<a.all.size()
       <<" first_total_width_us="<<f.second-f.first<<" model_final_rpm="<<p.rpm<<" ecu_rpm="<<o.c.ram[0x3b]*40<<" resets="<<o.resets<<"\n";
 }
}
