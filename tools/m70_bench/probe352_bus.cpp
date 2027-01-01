#include "../m43_phase_bench/m43_cpu.hpp"
#include <iostream>
#include <stdexcept>
#include <iomanip>
#include <tuple>
using namespace motronic::m43::cpu;
struct Event {u16 pc,address;u64 step,cycle;bool input;u8 configValue;};
struct Trace {std::string stop;u64 steps,cycles;std::vector<Event> events;};
struct End {std::string reason;};
static void check(bool ok,const char* msg){if(!ok)throw std::runtime_error(msg);}
static Trace trace(const vector<u8>& code,bool strict){
    Cpu51 cpu;cpu.standard_timer01=true;cpu.timed_adc=true;cpu.code=code;
    u16 beforePc=0;u64 completed=0;vector<Event> events;
    cpu.onIn=[&](u16 a)->u8{events.push_back({beforePc,a,completed,cpu.now,true,0});throw End{"EXTERNAL_INPUT_UNAVAILABLE"};};
    cpu.onOut=[&](u16 a,u8 v){events.push_back({beforePc,a,completed,cpu.now,false,v});if(strict)throw End{"EXTERNAL_OUTPUT_UNMODELED"};};
    cpu.onAdcSource=[](unsigned,u8)->u8{throw End{"CPU_ADC_UNAVAILABLE"};};
    cpu.onSerialRead=[]()->u8{throw End{"SERIAL_INPUT_UNAVAILABLE"};};
    cpu.onSerial=[](u8){throw End{"SERIAL_OUTPUT_UNAVAILABLE"};};
    cpu.reset();
    std::string stop="BOUNDED_LIMIT";
    try {
        for(;completed<10000;++completed){
            beforePc=cpu.pc;cpu.step();
            if(cpu.bad){stop="UNSUPPORTED_OPCODE";break;}
        }
    }catch(const End& end){stop=end.reason;}
    check(cpu.code==code,"code mutation");
    return {stop,completed,cpu.now,events};
}
static void print(const char* mode,const Trace& t){
    std::cout<<mode<<" stop="<<t.stop<<" instructions="<<t.steps<<" cycles="<<t.cycles<<" delivered_effects=0 engine=NOT_RUN\n";
    for(const auto& e:t.events)
        std::cout<<(e.input?"READ_BOUNDARY":"WRITE_INTENT")<<" pc=0x"<<std::hex<<std::setw(4)<<std::setfill('0')<<e.pc<<" address=0x"<<std::setw(4)<<e.address<<std::dec<<" before_step="<<e.step<<" cycle="<<e.cycle<<" delivery=NONE\n";
}
static bool same(const Trace&a,const Trace&b){
    if(a.stop!=b.stop||a.steps!=b.steps||a.cycles!=b.cycles||a.events.size()!=b.events.size())return false;
    for(size_t i=0;i<a.events.size();++i){const auto& x=a.events[i];const auto& y=b.events[i];if(std::tie(x.pc,x.address,x.step,x.cycle,x.input,x.configValue)!=std::tie(y.pc,y.address,y.step,y.cycle,y.input,y.configValue))return false;}
    return true;
}
int main(int argc,char** argv){
    if(argc!=3&&argc!=4)return 2;
    const bool control=argc==4&&std::string(argv[3])=="control520";
    if(argc==4&&!control)return 2;
    try{
        const auto rom=readFile(argv[1]),mask=readFile(argv[2]);check(rom.size()==32768&&mask.size()==8192,"original lengths");
        auto code=assemble(rom,mask);
        auto strict=trace(code,true),passive=trace(code,false);
        check(strict.stop=="EXTERNAL_OUTPUT_UNMODELED"&&!strict.events.empty()&&strict.events.size()==1&&!strict.events[0].input,"strict boundary");
        check(passive.stop=="EXTERNAL_INPUT_UNAVAILABLE"&&passive.events.back().input,"observed input boundary");
        check(strict.events.front().address==0xa081&&passive.events.back().address==0xa040,"unexpected peripheral decode access");
        if(!control){
            check(strict.steps==12&&strict.cycles==18&&strict.events.front().pc==0x600c,"352 strict boundary");
            check(passive.steps==2372&&passive.cycles==3768&&passive.events.size()==14&&passive.events.back().pc==0x6153,"352 observed boundary");
        }else{
            check(strict.steps==12&&strict.cycles==18&&strict.events.front().pc==0x5c0c,"520 strict boundary");
            check(passive.steps==2349&&passive.cycles==3733&&passive.events.size()==14&&passive.events.back().pc==0x5cea,"520 observed bus boundary");
        }
        const vector<u16> expected=control?vector<u16>{0xa081,0xa010,0xa011,0xa040,0xa041,0xa002,0xa003,0xa004,0xa005,0xa008,0xa009,0xa021,0xa020}
            :vector<u16>{0xa081,0xa010,0xa011,0xa040,0xa041,0xa009,0xa021,0xa020,0xa002,0xa003,0xa004,0xa005,0xa008};
        for(size_t i=0;i<expected.size();++i)check(!passive.events[i].input&&passive.events[i].address==expected[i],"peripheral sequence mismatch");
        // Physical reference: bmwman91, S2Forum S702 information, post #10.
        // Ordinary startup PPI configuration only. Never accepted as proof of
        // the board/chip identity or used as a reply/gate on either ROM.
        const vector<std::pair<u16,u8>> measured175={{0xa081,0x01},{0xa010,0x81},{0xa011,0x81},{0xa040,0xff},{0xa041,0xff},{0xa002,0},{0xa003,0},{0xa004,0},{0xa005,0},{0xa008,0},{0xa009,0},{0xa021,0xd7},{0xa020,0xff}};
        vector<std::pair<u16,u8>> observed;
        for(size_t i=0;i<expected.size();++i)observed.emplace_back(passive.events[i].address,passive.events[i].configValue);
        unsigned sameAddressOrder=0,samePairs=0;
        for(size_t i=0;i<observed.size();++i){
            if(observed[i].first==measured175[i].first)++sameAddressOrder;
            if(std::find(measured175.begin(),measured175.end(),observed[i])!=measured175.end())++samePairs;
        }
        check(sameAddressOrder==(control?13:5)&&samePairs==(control?11:13),"measured 175 reference comparison");
        std::cout<<"REFERENCE_175 matched_pairs="<<samePairs<<"/13 matched_address_order="<<sameAddressOrder<<"/13 physical_equivalence=UNPROVEN\n";
        check(same(strict,trace(code,true))&&same(passive,trace(code,false)),"trace failed repeat");
        check(readFile(argv[1])==rom&&readFile(argv[2])==mask,"input mutation");
        std::cout<<"PROFILE "<<(control?"M40_520_REFERENCE":"M70_352_REFERENCE")<<"\n";
        print("STRICT",strict);print("TRACE_ONLY",passive);
        std::cout<<"PASS original ROM bus boundary; empty device delivery; no native engine work\n";
    }catch(const std::exception&e){std::cerr<<e.what()<<"\n";return 1;}
}
