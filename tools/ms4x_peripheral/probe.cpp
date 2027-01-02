// Passive CPU-only reset qualification for a complete MS42/MS43 image or ME7.2 candidate image.
// No external ASIC replies, bootloader entry, transport, auth or engine signals.
#include "sim/machine.hpp"
#include "c167_intent.hpp"
#include "c167_bus_observation.hpp"
#include "normal_reset.hpp"
#include <algorithm>
#include <fstream>
#include <iostream>
#include <iterator>
#include <stdexcept>
#include <vector>
using namespace oc166::sim;
using Bytes=std::vector<std::uint8_t>;
struct Boundary {};
class StrictFlash final : public Device {
    const Bytes original_;
    Machine* guarded_cpu_=nullptr;
    void validate_bus() {
        if(guarded_cpu_ && !(guarded_cpu_->sfr_peek(reg::BUSCON0)&0x0400u)) {
            ++disabledAccess;throw Boundary{};
        }
    }
public:
    void guard_normal_bus(Machine& cpu){guarded_cpu_=&cpu;}
    std::uint64_t reads=0, writeAttempts=0, outside=0, disabledAccess=0; Addr writeAddress=0;
    explicit StrictFlash(Bytes original):original_(std::move(original)){}
    std::string name()const override{return "candidate_external_flash";}
    std::uint8_t read8(Addr a)override{
        validate_bus();
        if(a>=original_.size()){++outside;throw Boundary{};}
        ++reads;return original_[a];
    }
    std::uint8_t peek8(Addr a)override{return read8(a);}
    void write8(Addr a,std::uint8_t)override{validate_bus();writeAddress=a;++writeAttempts;throw Boundary{};}
    void poke8(Addr a,std::uint8_t)override{writeAddress=a;++writeAttempts;throw Boundary{};}
    const Bytes& image()const{return original_;}
};
static Bytes file(const char*path){std::ifstream f(path,std::ios::binary);if(!f)throw std::runtime_error("ROM missing");return {std::istreambuf_iterator<char>(f),{}};}
static const char* label(Stop s){switch(s){case Stop::None:return "BUDGET";case Stop::Unmodelled:return "UNMODELED_REGISTER_OR_BUS";case Stop::Undefined:return "UNSUPPORTED_OPCODE";case Stop::Reset:return "RESET";case Stop::Idle:return "IDLE";case Stop::PowerDown:return "POWER_DOWN";default:return "OTHER_STOP";}}
struct RegisterObservation{
    std::uint64_t instruction; Addr address; std::uint16_t value;
    bool operator==(const RegisterObservation&)const=default;
};
struct Result{
    std::uint64_t instructions=0,cycles=0,reads=0,writes=0,outside=0,unmodelled=0,disabledAccess=0;std::string stop, boundary;std::uint16_t addrsel3=0,buscon3=0,buscon0=0,rp0h=0,initial_buscon0=0,initial_syscon=0;Addr writeAddress=0, boundaryAddress=0, boundaryPC=0;bool boundaryWrite=false;std::uint16_t syscon=0;
    unsigned observedAccessBytes=0;
    std::vector<RegisterObservation> configWrites;
    bool operator==(const Result&)const=default;
};
static Result probe(const Bytes& image,bool pinConfig,unsigned clock,std::optional<ms4x::NormalReset> reset=std::nullopt,bool observeBus=false){
    auto f=std::make_shared<StrictFlash>(image);
    Board board;board.name="Candidate C167 CPU map";board.cpu=oc166::isa::Cpu::C167;board.clock_hz=clock;
    board.iram_start=0xf600;board.chip_selects[0]=f;board.interrupts=c167_interrupts();
    if(reset){board.buscon0_reset=reset->buscon0;board.syscon_reset=reset->syscon;board.rp0h_reset=reset->rp0h;}
    // No fabricated peripheral devices or configured port states.
    Machine cpu(std::move(board));cpu.stop_on_unmodelled=true;cpu.stop_on_undefined=true;cpu.stop_on_reset=true;
    // PICON is a documented on-chip input-threshold configuration latch.
    // No external pin level is provided by this latch-only qualification.
    if(pinConfig)cpu.set_hook(0xF1C4,SfrHook{});
    if(reset){cpu.bus_timing=true;f->guard_normal_bus(cpu);}
    Result out;
    try{
        cpu.reset();
        out.initial_buscon0=cpu.sfr_peek(reg::BUSCON0);out.initial_syscon=cpu.sfr_peek(reg::SYSCON);
        if(reset&&(out.initial_buscon0!=reset->buscon0 || out.initial_syscon!=reset->syscon || cpu.sfr_peek(reg::RP0H)!=reset->rp0h))
            throw std::runtime_error("reset registers differ from documented values");
        if(observeBus)cpu.on_access=[&](const Access& a){
            if(a.kind!=AccessKind::Write)return;
            // Documented EBC configuration SFRs only, never unknown device payload.
            if(a.address==reg::SYSCON || a.address==reg::ADDRSEL1+4 || a.address==reg::BUSCON1+4){
                if(a.size!=2)throw std::runtime_error("unsupported partial configuration write");
                out.configWrites.push_back({cpu.instructions(),a.address,cpu.sfr_peek(a.address)});
            }
            const auto& u=cpu.unmodelled();
            if(!u.empty()&&u.front().write&&u.front().what.starts_with("CS3")&&a.address==u.front().address){
                if(out.observedAccessBytes)throw std::runtime_error("duplicate CS3 observer event");
                out.observedAccessBytes=a.size;
            }
        };
        out.stop=label(cpu.run(100000));
    }catch(const Boundary&){out.stop=f->disabledAccess?"DISABLED_CS0_BOUNDARY":"EXTERNAL_BUS_BOUNDARY";}
    out.disabledAccess=f->disabledAccess;
    out.instructions=cpu.instructions();out.cycles=cpu.cycles();out.reads=f->reads;out.writes=f->writeAttempts;out.writeAddress=f->writeAddress;out.outside=f->outside;out.unmodelled=cpu.unmodelled().size(); if(out.unmodelled){const auto& u=cpu.unmodelled().front();out.boundary=u.what+(u.write?" write":" read");out.boundaryAddress=u.address;out.boundaryPC=u.pc;out.boundaryWrite=u.write;std::cerr<<"first "<<out.boundary<<"\n";}
    out.addrsel3=cpu.sfr_peek(oc166::sim::reg::ADDRSEL1+4);out.buscon3=cpu.sfr_peek(oc166::sim::reg::BUSCON1+4);
    out.buscon0=cpu.sfr_peek(oc166::sim::reg::BUSCON0);out.rp0h=cpu.sfr_peek(oc166::sim::reg::RP0H);out.syscon=cpu.sfr_peek(reg::SYSCON);
    if(f->image()!=image)throw std::runtime_error("ROM modified");
    return out;
}
int main(int argc,char**argv){
    if(argc!=2 && argc!=3 && argc!=4)return 2;
    const bool matrix=argc==4 && std::string(argv[3])=="--external-reset-matrix";
    const bool observeBus=argc==4 && std::string(argv[3])=="--cs3-bus-observation";
    if(argc==4&&!matrix&&!observeBus)return 2;
    if(observeBus && std::string(argv[2])=="ME72")return 2;
    unsigned clock=24000000;
    if(argc>=3){if(std::string(argv[2])=="MS42")clock=20000000;else if(std::string(argv[2])!="ME72" && std::string(argv[2])!="MS43")return 2;}
    try{
        auto image=file(argv[1]);if(image.size()!=524288)throw std::runtime_error("requires complete 512KiB image");
        if(argc>=3 && std::string(argv[2])=="ME72" && std::all_of(image.begin(),image.begin()+32768,[](auto b){return b==0xff;})){std::cerr<<"BLOCKED_ERASED_PREFIX: first 32KiB absent; no candidate reset execution\n";return 3;}
        if(observeBus){
            // Reproduce the already qualified conditional prefix without
            // tracing, then with the read-only CPU access observer.
            auto baseline=probe(image,true,clock),t=probe(image,true,clock,std::nullopt,true);
            auto repeat=probe(image,true,clock,std::nullopt,true);
            if(!(t==repeat) || t.instructions!=baseline.instructions || t.cycles!=baseline.cycles ||
               t.boundary!=baseline.boundary || t.boundaryPC!=baseline.boundaryPC ||
               t.boundaryAddress!=baseline.boundaryAddress || t.unmodelled!=baseline.unmodelled ||
               t.addrsel3!=baseline.addrsel3 || t.buscon3!=baseline.buscon3 ||
               t.syscon!=baseline.syscon || t.buscon0!=baseline.buscon0 ||
               t.rp0h!=baseline.rp0h || t.stop!=baseline.stop ||
               t.writes || t.outside || t.disabledAccess || !t.boundaryWrite ||
               !t.boundary.starts_with("CS3") || !t.observedAccessBytes)
                throw std::runtime_error("observed boundary disagrees with original conditional prefix");
            const auto shape=ms4x::describe_write(t.addrsel3,t.buscon3,t.syscon,
                                                t.boundaryAddress,t.observedAccessBytes);
            if(!shape)throw std::runtime_error("unqualified CPU write shape");
            for(const auto& w:t.configWrites)std::cout<<"EBC_CONFIG_WRITE step="<<w.instruction
                <<" SFR="<<std::hex<<w.address<<" value="<<w.value<<std::dec<<"\n";
            std::cout<<"CS3_BUS_OBSERVATION target="<<argv[2]<<" steps="<<t.instructions
                <<" model_cycles="<<t.cycles<<" pc="<<std::hex<<t.boundaryPC<<" addr="<<t.boundaryAddress
                <<" ADDRSEL3="<<t.addrsel3<<" BUSCON3="<<t.buscon3<<" SYSCON="<<t.syscon<<std::dec
                <<" access_bytes="<<shape->access_bytes<<" bus_bits="<<shape->bus_bits
                <<" logical_cycle_intent="<<shape->cycle_count<<" lanes="<<ms4x::lane_name(shape->lanes)
                <<" multiplexed="<<shape->multiplexed<<" ALE_extended="<<shape->ale_lengthened
                <<" RW_delay_TCL="<<shape->rw_delay_tcl<<" tristate_waits="<<shape->tristate_wait_states
                <<" memory_waits=";
            if(shape->memory_wait_states)std::cout<<*shape->memory_wait_states;else std::cout<<"READY";
            std::cout<<" BHE_pin_enabled="<<shape->byte_enable_pin
                <<" write_config="<<(shape->separate_write_strobes?"WRL_WRH":"WR_BHE")
                <<" CS_unlatched="<<shape->cs_unlatched
                <<" raw_reserved_BUSCON3="<<std::hex<<shape->raw_reserved_buscon_bits<<std::dec
                <<" reserved_hardware=UNVERIFIED"
                <<" board_net=UNVERIFIED physical_pins=UNKNOWN data_payload=OMITTED no_reply=YES"
                <<" cold_repeat=PASS original_boundary=UNCHANGED ROM=UNCHANGED ENGINE=NOT_RUN\n";
            return 0;
        }
        if(matrix){
            // Explicit candidates; no physical strap is assumed. Five CS lines + four segment address
            // lines, both WRC states, all four bus types. 8MHz crystal documented for Siemens:
            // x2.5 (CLKCFG 000) for 20MHz MS42 and x3 (110) for 24MHz MS43.
            // ME72 has no qualified exact clock/crystal, so use the same model clock as legacy probe.
            unsigned clkcfg=std::string(argv[2])=="MS42"?0u:6u;
            for(unsigned btyp=0;btyp<4;btyp++)for(unsigned wrc=0;wrc<2;wrc++){
                auto reset=ms4x::external_reset(btyp,std::uint8_t((clkcfg<<5)|6u|wrc));
                if(!reset)throw std::runtime_error("invalid explicit candidate");
                auto a=probe(image,true,clock,reset),b=probe(image,true,clock,reset);
                if(!(a==b))throw std::runtime_error("nonrepeatable external-reset candidate");
                if(a.stop=="BUDGET"||a.stop=="RESET"||!a.instructions)throw std::runtime_error("unexpected CPU boundary");
                std::cout<<"NORMAL_RESET_CANDIDATE target="<<argv[2]<<" btyp="<<btyp<<" wrc="<<wrc
                    <<" initial_BUSCON0="<<std::hex<<a.initial_buscon0<<" initial_SYSCON="<<a.initial_syscon
                    <<" RP0H="<<reset->rp0h<<" final_BUSCON0="<<a.buscon0<<std::dec
                    <<" steps="<<a.instructions<<" model_cycles="<<a.cycles<<" flash_reads="<<a.reads
                    <<" flash_write_attempts="<<a.writes<<" disabled_accesses="<<a.disabledAccess
                    <<" outside="<<a.outside<<" unmodeled="<<a.unmodelled<<" stop="<<a.stop
                    <<" boundary="<<(a.boundary.empty()?"NONE":a.boundary)<<" addr="<<std::hex
                    <<(a.writes?a.writeAddress:a.boundaryAddress)<<std::dec
                    <<" cold_repeat=PASS ROM=UNCHANGED ENGINE=NOT_RUN STRAPS=HYPOTHESIS\n";
            }
            return 0;
        }
        for(bool cfg:{false,true}){
        auto r=probe(image,cfg,clock);auto repeat=probe(image,cfg,clock);
        if(!(r==repeat))throw std::runtime_error("nonrepeatable reset");
        std::cout<<"C167 CPU_ONLY picon="<<cfg<<" steps="<<r.instructions<<" cycles="<<r.cycles<<" flash_reads="<<r.reads<<" write_attempts="<<r.writes<<" outside="<<r.outside<<" unmodeled="<<r.unmodelled<<" stop="<<r.stop<<" cold_repeat=PASS ROM=UNCHANGED ENGINE=NOT_RUN\n";
        if(argc==3){std::cout<<argv[2]<<" board clock="<<clock<<" boundary="<<r.boundary<<" ADDRSEL3="<<std::hex<<r.addrsel3<<" BUSCON3="<<r.buscon3;if(std::string(argv[2])=="ME72")std::cout<<" flash_write_address="<<r.writeAddress;std::cout<<std::dec<<"\n"; if(r.boundary.starts_with("CS3")){auto start=static_cast<Addr>(r.addrsel3 & 0xfff0)<<8;auto size=1u<<(12+(r.addrsel3&15));if((r.addrsel3&15)>11 || !(r.buscon3&0x400) || !r.boundaryWrite || r.boundaryAddress<start || r.boundaryAddress>=start+size)throw std::runtime_error("invalid CS3 observation");std::cout<<"CS3_INTENT pc="<<std::hex<<r.boundaryPC<<" addr="<<r.boundaryAddress<<" base="<<start<<" size="<<size<<" bus_type="<<((r.buscon3>>6)&3)<<" direction=write device=UNVERIFIED no_reply=YES"<<std::dec<<"\n";}}
        // Additional observations only: no new Device is attached, no board pin is driven.
        if(r.boundary.starts_with("CS3")){
            const auto w=ms4x::decode_window(r.addrsel3,r.buscon3);
            if(!w || !w->contains(r.boundaryAddress) || !w->selects_cycle(r.boundaryWrite))throw std::runtime_error("inconsistent EBC window");
            std::cout<<"CPU_CS3_CONFIG mode="<<unsigned(w->mode)<<" read="<<w->selects_cycle(false)
                     <<" write="<<w->selects_cycle(true)<<" mem_waits=";
            if(w->memory_wait_states)std::cout<<*w->memory_wait_states;else std::cout<<"READY";
            std::cout<<" candidate_RP0H="<<std::hex<<r.rp0h<<std::dec<<" physical_straps=UNKNOWN board_net=UNVERIFIED\n";
        }
        if(argc==3 && std::string(argv[2])=="ME72" && r.writes){
            std::cout<<"ME72_CANDIDATE_CS0_WRITE addr="<<std::hex<<r.writeAddress<<" BUSCON0="<<r.buscon0
                     <<" RP0H="<<r.rp0h<<std::dec<<" actual_reset_map=UNVERIFIED no_reply=YES\n";
        }
        if(!r.instructions)return 1;
        }return 0;
    }catch(const std::exception&e){std::cerr<<e.what()<<"\n";return 1;}
}
