// Passive startup comparison; no emulated authorization, no engine crank.
#include <algorithm>
#include <array>
#include <cstdint>
#include <fstream>
#include <functional>
#include <iostream>
#include <iterator>
#include <stdexcept>
#include <string>
#include <vector>
#include <set>
using namespace std;
using u8=uint8_t;using u16=uint16_t;using u64=uint64_t;
struct Stop{const char* reason;};
#include "core51_guard.inc"
#include "oem_start_observer.hpp"
static vector<u8> read_file(const char* p){ifstream f(p,ios::binary);if(!f)throw runtime_error("missing image");return {istreambuf_iterator<char>(f),istreambuf_iterator<char>()};}
int main(int argc,char**argv){
 if(argc!=4)return 2;
 const string mode=argv[3];
 if(mode!="strict" && mode!="legacy_idle" && mode!="legacy_low")return 2;
 auto r=read_file(argv[1]), m=read_file(argv[2]); Cpu51 c;
 if(m.size()!=8192)return 3;
 if(r.size()==32768){copy(m.begin(),m.end(),c.code.begin());copy(r.begin()+8192,r.end(),c.code.begin()+8192);copy(r.begin(),r.end(),c.code.begin()+32768);}
 else if(r.size()==65536&&equal(m.begin(),m.end(),r.begin()))c.code=r;else return 3;
 const auto old=c.code;
 unsigned reads=0,writes=0,application=0, n=0; set<u16> seen;
 // Experiment only: reuse old board's ordinary digital inputs, with no external serial
 // or other new device responses. All external writes remain unimplemented.
 bool reference=(mode!="strict");
 c.onIn=[&](u16 a)->u8{
    if(reference && a==0xA040){++reads;return mode=="legacy_low"?0x08:0x88;}
    throw Stop{"unmodeled_external_input"};
 };
 c.onOut=[&](u16,u8){++writes;};
 c.reset();
 string why="instruction_budget";
 try{for(;n<200000&&c.now<200000;++n){
   const auto pc=c.pc;
   if(pc>=0x2000)++application;
   seen.insert(pc);
   
   c.step();if(c.bad){why="unsupported_opcode";break;}
 }}catch(Stop& e){why=e.reason;}
 motronic::m43::OemStartObserver observer;
 using namespace motronic::m43;
 const auto t=std::chrono::steady_clock::now();
 observer.open("bounded-cpu-comparison",t);
 const auto boundary=why=="unmodeled_external_input"?Boundary::ExternalPeripheral:
    why=="serial_boundary"?Boundary::SerialBoundary:
    why=="instruction_budget"?Boundary::InstructionBudget:Boundary::Other;
 auto chain=observer.poll(t,std::chrono::milliseconds(500),boundary,true);
 cout<<"SUMMARY "<<argv[1]<<" "<<mode<<" completed="<<n<<" cycles="<<c.now<<" app_steps="<<application<<" distinct_pc="<<seen.size()<<" standard_input_reads="<<reads<<" external_writes="<<writes<<" stop="<<why<<" unchanged="<<(c.code==old)<<" engine_start=NOT_RUN dme_permission="<<display(chain.dme_status)<<" oem_chain="<<evidence(chain.inventory.matched)<<" source="<<evidence(chain.inventory.source)<<" cpu_boundary="<<boundary_name(chain.boundary)<<"\n";
 return c.code==old?0:1;
}
