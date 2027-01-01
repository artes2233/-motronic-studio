#include <algorithm>
#include <array>
#include <cstdint>
#include <fstream>
#include <functional>
#include <iostream>
#include <iterator>
#include <stdexcept>
#include <string>
#include <tuple>
#include <vector>
using namespace std;
using u8=uint8_t;using u16=uint16_t;using u32=uint32_t;using u64=uint64_t;
#include "../worker12/core51.inc"

struct Attempt {u16 pc,address;u8 value;};
struct Result {
    string stop;u16 pc;unsigned instructions;u64 cycles;vector<Attempt> attempts;
};
static void require(bool ok,const string& why){if(!ok)throw runtime_error(why);}
static vector<u8> input(const string& path){
    ifstream f(path,ios::binary);require(bool(f),"cannot open archive");
    vector<u8> d((istreambuf_iterator<char>(f)),istreambuf_iterator<char>());
    require(d.size()==32768,"unexpected image size");
    static const string id="020500002325373553861403274M06";
    require(equal(id.begin(),id.end(),d.begin()+0x4b7a),"unexpected EML archive identity");
    return d;
}
static vector<pair<u16,u16>> vectors(const vector<u8>& d){
    vector<pair<u16,u16>> result;
    // Logical vector addresses per MCS-51; no assumption of exact silicon.
    for(u16 v:{0x0000,0x0003,0x0013,0x001b,0x0023,0x002b}){
        require(d[v]==0x02,"missing vector LJMP");
        unsigned dest=(unsigned(d[v+1])<<8)|d[v+2];
        require(dest+2<d.size()&&d[dest]==0x02,"invalid vector trampoline");
        u16 handler=(u16(d[dest+1])<<8)|d[dest+2];
        require(handler<d.size()&&d[handler]!=0xff,"invalid handler");
        result.emplace_back(v,handler);
    }
    return result;
}
// Restrict execution to generic MCS-51 startup operations whose operands are
// known without inputs. No mask ROM, modem/transport, real hardware, or
// guessed XDATA peripheral. The trace-only pass consumes output instructions
// solely as passive attempted bus transactions; nothing is installed as a
// mapped device, and it stops before any unknown state is read.
static Result run(const vector<u8>& rom,bool traceOnly){
    Cpu51 cpu;
    cpu.reset();
    copy(rom.begin(),rom.end(),cpu.code.begin());
    const auto before=cpu.code;
    vector<Attempt> attempted;
    u16 currentPc=0;
    bool outputSeen=false;
    cpu.onOut=[&](u16 address,u8 value){
        require(traceOnly&&cpu.code[currentPc]==0xf0,"unexpected external output");
        attempted.push_back({currentPc,address,value});outputSeen=true;
    };
    auto unavailable=[](){throw runtime_error("unqualified input/access");};
    cpu.onIn=[&](u16)->u8{unavailable();return 0;};
    cpu.onRamRead=[&](u16)->u8{unavailable();return 0;};
    cpu.onRamWrite=[&](u16,u8){unavailable();};
    cpu.onSerial=[&](u8){unavailable();};
    cpu.onSerialRead=[&]()->u8{unavailable();return 0;};
    cpu.onAdcSource=[&](unsigned,u8)->u8{unavailable();return 0;};

    unsigned executed=0;
    string reason;
    while(executed<64){
        currentPc=cpu.pc;
        unsigned pc=currentPc;
        if(pc>=rom.size()){reason="CODE_UNAVAILABLE";break;}
        u8 op=rom[pc];unsigned len=0;
        switch(op){
            case 0x02: case 0x12: case 0x90: case 0x75: len=3;break;
            case 0x74: case 0x64: case 0xf5: len=2;break;
            case 0xe4: case 0xf0: len=1;break;
            case 0x20: reason="UNINITIALIZED_INTERNAL_STATUS";break;
            case 0xe0: reason="EXTERNAL_READ_UNMAPPED";break;
            default: reason="OPERATION_UNQUALIFIED";break;
        }
        if(len==0)break;
        if(pc+len>rom.size()){reason="CODE_UNAVAILABLE";break;}
        if(op==0x75&&rom[pc+1]!=0x81){reason="SPECIAL_REGISTER_UNQUALIFIED";break;}
        if(op==0xf5&&rom[pc+1]>=0x80){reason="SPECIAL_REGISTER_UNQUALIFIED";break;}
        if(op==0x02||op==0x12){
            const unsigned target=(unsigned(rom[pc+1])<<8)|rom[pc+2];
            if(target>=rom.size()){reason="CODE_UNAVAILABLE";break;}
            if(op==0x12&&(cpu.sfr[Cpu51::SP]<0x80||cpu.sfr[Cpu51::SP]>0xfd)){
                reason="STACK_LAYOUT_UNQUALIFIED";break;
            }
        }
        if(op==0xf0){
            const u16 address=cpu.dptr();
            const u8 value=cpu.sfr[Cpu51::ACC];
            if(!traceOnly){attempted.push_back({currentPc,address,value});reason="FIRST_EXTERNAL_WRITE_UNMAPPED";break;}
            if(address<0x400){reason="XRAM_UNMAPPED";break;}
            outputSeen=false;
        }
        cpu.step();
        ++executed;
        require(!cpu.bad,"unexpected CPU trap");
        if(op==0xf0)require(outputSeen,"write transaction not observed");
        // No interrupts are injected. Before the first unknown input, all
        // instructions use the architectural subset; firmware never set IE.
        require((cpu.sfr[Cpu51::IEN0]&0x80)==0,"unexpected interrupt enable");
    }
    if(reason.empty())reason="BOUNDED_LIMIT";
    require(cpu.code==before,"ROM changed");
    require(all_of(cpu.xram.begin(),cpu.xram.end(),[](u8 x){return x==0;}),"unexpected XRAM mutation");
    return {reason,cpu.pc,executed,cpu.now,attempted};
}
static bool same(const Result& a,const Result& b){
    if(tie(a.stop,a.pc,a.instructions,a.cycles)!=tie(b.stop,b.pc,b.instructions,b.cycles)||a.attempts.size()!=b.attempts.size())return false;
    for(size_t i=0;i<a.attempts.size();++i){
        const auto& x=a.attempts[i];const auto& y=b.attempts[i];
        if(tie(x.pc,x.address,x.value)!=tie(y.pc,y.address,y.value))return false;
    }
    return true;
}
static void print(const char* mode,const Result& r){
    cout<<mode<<" stop="<<r.stop<<" pc="<<hex<<r.pc<<dec<<" instructions="<<r.instructions
        <<" generic_cycles="<<r.cycles<<" attempted_writes="<<r.attempts.size()
        <<" device_effects=0 native_eml=NOT_RUN\n";
    for(const auto& a:r.attempts)
        cout<<"WRITE_INTENT pc="<<hex<<a.pc<<" address="<<a.address<<" value="<<unsigned(a.value)
            <<dec<<" delivery=NONE\n";
}
int main(int argc,char**argv){
    if(argc!=2)return 2;
    try{
        auto d=input(argv[1]);const auto before=d;
        auto v=vectors(d);
        const vector<pair<u16,u16>> expectedVectors={{0,0x46f0},{3,0x0e00},{0x13,0x0af0},{0x1b,0x0d44},{0x23,0x7727},{0x2b,0x5212}};
        require(v==expectedVectors,"unexpected vector map");
        auto strict=run(d,false),trace=run(d,true);
        require(strict.stop=="FIRST_EXTERNAL_WRITE_UNMAPPED"&&strict.pc==0x46f7&&strict.instructions==5&&strict.cycles==9&&strict.attempts.size()==1,"strict boundary");
        require(trace.stop=="UNINITIALIZED_INTERNAL_STATUS"&&trace.pc==0x65a5&&trace.instructions==17&&trace.cycles==29&&trace.attempts.size()==4,"trace-only boundary");
        require(same(strict,run(d,false))&&same(trace,run(d,true)),"non-deterministic CPU trace");
        require(input(argv[1])==before,"input file modified");
        print("STRICT",strict);print("TRACE_ONLY",trace);
        cout<<"PASS original EML archive generic CPU startup prefix; board mapping UNVERIFIED; no native throttle output\n";
    }catch(const exception& e){cerr<<e.what()<<"\n";return 1;}
}
