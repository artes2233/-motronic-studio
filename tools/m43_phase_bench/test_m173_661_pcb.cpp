#include "m43_cpu.hpp"
#include "m173_661_pcb.hpp"
#include <cassert>
#include <cmath>
#include <iostream>
#include <string>
using namespace motronic::m43;
using namespace motronic::m43::cpu;
using namespace motronic::m43::board661;
static PlantInputs nominal(){
    PlantInputs s;
    s.relayPowered=true;s.ignition=true;s.batteryV=13.8;s.tpsPct=0;
    s.vafV=1.3;s.ectC=80;s.iatC=20;s.lambdaV=.8;s.knock12V=2;s.knock34V=2.5;
    return s;
}
static void testBoard(){
    for(auto b:{Board::M173_660,Board::M173_661}){
        assert(connectorPin(b,Wire::Cam)==16&&connectorPin(b,Wire::CamGround)==44);
    }
    assert(!connectorPin(Board::Late277,Wire::Cam)&&!connectorPin(Board::Late277,Wire::CamGround));
    assert(shaftPins[0].packagePin==36&&shaftPins[1].packagePin==25);
    assert(shaftPins[1].connectorPin==16);
    for(unsigned ch=0;ch<8;++ch)assert(adcPins[ch].channel==ch&&adcPins[ch].packagePin==20-ch);
    assert(!adcPins[6].connectorPin&&!adcPins[7].connectorPin);
    auto g=commandRoute(Board::M173_661,34),h=commandRoute(Board::M173_661,33);
    assert(g&&h&&g->cylinders[0]==2&&g->cylinders[1]==4&&h->cylinders[0]==1&&h->cylinders[1]==3);
    assert(g->connectorPins[0]==3&&g->connectorPins[1]==4&&h->connectorPins[0]==32&&h->connectorPins[1]==31);
    assert(!commandRoute(Board::M173_660,34)&&!commandRoute(Board::Late277,33)&&!commandRoute(Board::M173_661,36));
    auto s=nominal();
    AnalogModel a(Board::M173_661,s,true);
    assert(a.voltage(0)==1.3);
    assert(std::abs(*a.voltage(1)-13.8*14700.0/70900.)<1e-12);
    assert(std::abs(*a.voltage(2)-5.*2500/3500)<1e-12);
    assert(std::abs(*a.voltage(3)-5.*323/1323)<1e-12);
    assert(a.voltage(4)==.5);
    assert(!a.raw(5,0)&&!a.raw(6,0)&&!a.raw(7,0)&&!a.raw(0,0x66));
    auto unknown=AnalogModel(Board::M173_661,s,false);
    for(unsigned ch=0;ch<8;++ch)assert(!unknown.raw(ch,0)&&!AnalogModel(Board::M173_660,s,true).raw(ch,0)&&!AnalogModel(Board::Late277,s,true).raw(ch,0));
    s.tpsFault=true;s.ectFault=true;
    auto faulty=AnalogModel(Board::M173_661,s,true);
    assert(!faulty.raw(3,0)&&!faulty.raw(4,0)&&faulty.raw(2,0));
    s.relayPowered=false;
    for(unsigned ch=0;ch<8;++ch)assert(!AnalogModel(Board::M173_661,s,true).raw(ch,0));
    for(unsigned ch=0;ch<5;++ch){
        // Real C515 ADC instruction entry with *model* input; not a native ROM reading.
        Cpu51 c;c.reset();c.timed_adc=true;
        c.onAdcSource=[&](unsigned which,u8 dapr){assert(which==ch);auto raw=a.raw(which,dapr);assert(raw);return *raw;};
        const vector<u8> program={0x75,0xd8,u8(ch),0x75,0xda,0,0x20,0xdc,0xfd,0xe5,0xd9,0x80,0xfe};
        std::copy(program.begin(),program.end(),c.code.begin());
        for(int i=0;i<20;++i)c.step();
        assert(c.sfr[Cpu51::ACC]==*a.raw(ch,0)&&c.adc_completed==1);
    }
    auto bus=ppiHighAddress(0xa081);
    assert(bus[0].physicalPin==63&&bus[0].level&&bus[1].physicalPin==64&&!bus[1].level&&bus[2].physicalPin==65&&bus[2].level);
    StartupLatchCandidate p;
    assert(!p.candidateReady()&&!p.candidateLowApertureSelected(0));
    for(auto x:measuredEarlyInit)assert(p.accept(x.addr,x.data));
    assert(p.candidateReady()&&p.matched()==13&&p.candidateLowApertureSelected(0x3ff)&&!p.candidateLowApertureSelected(0x400));
    assert(!p.accept(0xa081,1)&&!p.candidateReady());
    p.reset();assert(p.matched()==0&&!p.accept(0xa081,0)&&!p.accept(0xa081,1));p.reset();assert(p.accept(0xa081,1));
    std::cout<<"PASS 661 ADC DC divider + five model channels via CPU SFR; distinct CKP/CMP connector/package pins; paired command routes; exact startup latch fixture\n";
}
struct Halt { const char* reason; };
struct Result {
    u64 completed=0,cycles=0;unsigned matches=0,ramWrites=0,ramReads=0,adcModel=0;
    bool complete=false,unchanged=false;u16 address=0;
    std::string reason;
    bool operator==(const Result& o)const{return completed==o.completed&&cycles==o.cycles&&matches==o.matches&&ramWrites==o.ramWrites&&ramReads==o.ramReads&&adcModel==o.adcModel&&complete==o.complete&&unchanged==o.unchanged&&address==o.address&&reason==o.reason;}
};
static Result probe(const vector<u8>& image,bool boardCandidate){
    Cpu51 c;c.code=image;c.standard_timer01=true;c.timed_adc=true;
    StartupLatchCandidate p;Sram6264 ram;ram.rails(true,true);
    AnalogModel analog(Board::M173_661,nominal(),true);
    Result r;
    c.onOut=[&](u16 a,u8 v){if(!p.accept(a,v)){r.address=a;throw Halt{"UNMODELED_EXTERNAL_WRITE"};}r.complete=p.candidateReady();};
    c.onIn=[&](u16 a)->u8{r.address=a;throw Halt{"UNMODELED_EXTERNAL_READ"};};
    c.onRamRead=[&](u16 a)->u8{
        if(!boardCandidate||!p.candidateLowApertureSelected(a)){r.address=a;throw Halt{"SRAM_SELECTION_UNVERIFIED"};}
        ++r.ramReads;auto b=ram.read(a,false,true,false,true);if(!b.value){r.address=a;throw Halt{"SRAM_DATA_UNKNOWN"};}return *b.value;};
    c.onRamWrite=[&](u16 a,u8 v){
        if(!boardCandidate||!p.candidateLowApertureSelected(a)){r.address=a;throw Halt{"SRAM_SELECTION_UNVERIFIED"};}
        ++r.ramWrites;if(!ram.write(a,false,true,false,v))throw Halt{"SRAM_WRITE_UNKNOWN"};};
    c.onAdcSource=[&](unsigned ch,u8 range)->u8{
        if(boardCandidate){auto v=analog.raw(ch,range);if(v){++r.adcModel;return *v;}}
        throw Halt{"ANALOG_SOURCE_UNAVAILABLE"};};
    c.onSerialRead=[]()->u8{throw Halt{"SERIAL_UNAVAILABLE"};};
    c.onSerial=[](u8){throw Halt{"SERIAL_UNAVAILABLE"};};
    c.reset();
    r.reason="BUDGET";
    try{for(;r.completed<200;++r.completed){c.step();if(c.bad){r.reason="UNSUPPORTED_OPCODE";break;}}}
    catch(const Halt& e){r.reason=e.reason;}
    catch(const std::runtime_error&){r.reason="CPU_PERIPHERAL_UNAVAILABLE";}
    r.cycles=c.now;r.matches=p.matched();r.unchanged=c.code==image;
    return r;
}
int main(int argc,char**argv){
    testBoard();
    if(argc==1)return 0;
    if(argc!=7)return 2;
    const auto mask=readFile(argv[1]);
    const char* variants[]={"276","277","660","661","661_KAT"};
    for(unsigned i=0;i<5;++i){
        auto rom=readFile(argv[i+2]);auto image=assemble(rom,mask);
        // Only exact 661 / 661 KAT full external image as candidate for 661 PCB.
        // 276, 277, 660 compare ordinary startup words without giving SRAM/device effects.
        bool boardCandidate=i>=3&&rom.size()==65536;
        auto a=probe(image,boardCandidate),b=probe(image,boardCandidate);
        assert(a==b&&a.unchanged&&a.reason!="BUDGET"&&a.matches<=13);
        if(!boardCandidate)assert(a.ramWrites==0&&a.ramReads==0&&a.adcModel==0);
        std::cout<<variants[i]<<" "<<(boardCandidate?"CANDIDATE_661_LATCH":"COMPARISON_ONLY")
          <<" completed="<<a.completed<<" cycles="<<a.cycles<<" matched_early_init="<<a.matches<<"/13"
          <<" full_match="<<a.complete<<" candidate_ram_writes="<<a.ramWrites<<" candidate_ram_reads="<<a.ramReads
          <<" model_adc_samples="<<a.adcModel<<" stop="<<a.reason
          <<" address=0x"<<std::hex<<a.address<<std::dec<<" ROM=UNCHANGED reset_repeat=PASS engine=NOT_RUN\n";
    }
}
