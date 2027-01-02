#pragma once
#include "m43_cpu.hpp"
#include "m173_661_pcb.hpp"
#include "m173_661_sram_cpu_bridge.hpp"
#include "c535_watchdog.hpp"
#include "../v12_mcs51_audit/c515_clockout.hpp"
#include <optional>
namespace motronic::m43::board661 {
namespace clock = motronic::v12::c515;
// Opt-in C535-family CPU for documented 661 or photo-matched 660 S700.
// Only 661 has qualified board clock frequency/DC ADC model; 660 is CPU-only.
// Default CPU and old 276 worker unchanged; no automatic engine or authorization provider.
class QualifiedCpu535 {
public:
    enum class Halt { Ready, ExternalWrite, ExternalRead, RamUnavailable, AdcUnavailable,
                      SerialUnavailable, SfrUnavailable, WatchdogReset, CpuUnavailable };
private:
    cpu::Cpu51 c_;
    Watchdog535 wd_;
    clock::ClockOut clk_{clock::Device::Sab80C535};
    const Board board_;
    AnalogModel analog_;
    const cpu::vector<cpu::u8> image_;
    Watchdog535::Action action_=Watchdog535::Action::Ordinary;
    Halt halted_=Halt::Ready;
    std::uint64_t instructions_=0,adcSamples_=0;
    std::optional<std::uint16_t> address_;
    // Present only when the caller opts in before executing the first instruction.
    // Cpu51 marks MOVC data operands in this bitmap, never instruction fetches.
    std::vector<bool> codeDataRead_;
    struct Shaft { bool ckp,cmp,sampledCmp,pendingT0=false; std::uint64_t origin=0,ckpEdges=0,cmpEdges=0; };
    std::optional<Shaft> shaft_;
    std::optional<m173_661::SramCpuBridge> sram_;
    static constexpr std::uint8_t wdBit=0x40;
    using A=Watchdog535::Action;
    using C=cpu::Cpu51;
    static std::uint8_t setBit(std::uint8_t value,bool high) {
        return static_cast<std::uint8_t>((value&~wdBit)|(high?wdBit:0));
    }
    void sync(){
        c_.sfr[C::IP0]=setBit(c_.sfr[C::IP0],wd_.wdts());
        c_.sfr[C::IEN0]=setBit(c_.sfr[C::IEN0],wd_.wdt());
        c_.sfr[C::IEN1]=setBit(c_.sfr[C::IEN1],wd_.swdt());
    }
    A classify() const {
        if(c_.code[c_.pc]!=0xd2)return A::Ordinary;
        switch(c_.code[static_cast<std::uint16_t>(c_.pc+1)]){
            case 0xae:return A::SetWdt;
            case 0xbe:return A::SetSwdt;
            default:return A::Ordinary;
        }
    }
    std::uint8_t filter(std::uint8_t addr,std::uint8_t requested){
        if(addr==C::IP0)return setBit(requested,wd_.wdts()); // WDTS read-only
        if(addr==C::IEN0||addr==C::IEN1){
            const bool set=addr==C::IEN0?wd_.wdt():wd_.swdt();
            const bool qualified=(addr==C::IEN0?action_==A::SetWdt:action_==A::SetSwdt);
            // Only explicit single-cycle SETB commands have been qualified here.
            // An unqualified write with that bit high stops even during a pulse rather than silently changes timer semantics.
            if((requested&wdBit)&&!qualified)throw Halt::SfrUnavailable;
            return setBit(requested,set);
        }
        return requested;
    }
    [[noreturn]] void stopAt(Halt why,std::uint16_t addr){address_=addr;throw why;}
    // Boundary-sampled logical waveform; no analog VR conditioning or native feedback.
    bool readShaftBit(std::uint8_t bit,bool value)const{
        if(bit!=0x90&&bit!=0xb4)return value;
        if(!shaft_)throw Halt::SfrUnavailable;
        return value&&(bit==0x90?shaft_->ckp:shaft_->cmp);
    }
    unsigned sampleT0(unsigned cycles,bool enabled){
        if(!shaft_){if(enabled)throw Halt::SfrUnavailable;return 0;}
        if(enabled&&!(c_.sfr[0xb0]&0x10))throw Halt::SfrUnavailable;
        unsigned counts=0;
        while(cycles--){
            if(enabled&&shaft_->pendingT0)++counts;
            shaft_->pendingT0=enabled&&shaft_->sampledCmp&&!shaft_->cmp;
            shaft_->sampledCmp=shaft_->cmp;
        }
        return counts;
    }
    void bind(){
        c_.standard_timer01=true;c_.timed_adc=true;c_.qualified_timer2=true;
        c_.filterSfrWrite=[this](auto a,auto v){return filter(a,v);};
        if(board_==Board::M173_661){
            c_.filterBitRead=[this](auto b,auto v){return readShaftBit(b,v);};
            c_.sampleT0=[this](auto cycles,auto enabled){return sampleT0(cycles,enabled);};
        }
        c_.onOut=[this](auto a,auto){stopAt(Halt::ExternalWrite,a);};
        c_.onIn=[this](auto a)->std::uint8_t{stopAt(Halt::ExternalRead,a);};
        c_.onRamWrite=[this](auto a,auto data){
            if(!sram_||sram_->transfer(a,data,c_.now).state!=m173_661::SramPinCycle::State::Written)
                stopAt(Halt::RamUnavailable,a);
        };
        c_.onRamRead=[this](auto a)->std::uint8_t{
            if(sram_) {
                auto res=sram_->transfer(a,std::nullopt,c_.now);
                if(res.state==m173_661::SramPinCycle::State::Driven&&res.value)return *res.value;
            }
            stopAt(Halt::RamUnavailable,a);
        };
        c_.onSerial=[](auto){throw Halt::SerialUnavailable;};
        c_.onSerialRead=[]()->std::uint8_t{throw Halt::SerialUnavailable;};
        c_.onAdcSource=[this](unsigned ch,std::uint8_t range)->std::uint8_t {
            if(auto val=analog_.raw(ch,range)){++adcSamples_;return *val;}
            throw Halt::AdcUnavailable;
        };
    }
public:
    QualifiedCpu535(cpu::vector<cpu::u8> image,PlantInputs inputs,bool reference)
        :QualifiedCpu535(Board::M173_661,std::move(image),inputs,reference){}
    QualifiedCpu535(Board board,cpu::vector<cpu::u8> image,PlantInputs inputs,bool reference)
        :board_(board),analog_(board,inputs,reference),image_(std::move(image)){
        if(board_!=Board::M173_661&&board_!=Board::M173_660)throw std::invalid_argument("unqualified C535 board");
        if(image_.size()!=65536)throw std::invalid_argument("M1.7.3 requires a full code image");
        powerCycle();
    }
    QualifiedCpu535(const QualifiedCpu535&)=delete;
    QualifiedCpu535&operator=(const QualifiedCpu535&)=delete;
    void powerCycle(){
        c_=C{};
        if(!codeDataRead_.empty()){std::fill(codeDataRead_.begin(),codeDataRead_.end(),false);c_.seen=&codeDataRead_;}
        wd_=Watchdog535{};c_.code=image_;bind();c_.reset();sync();
        action_=A::Ordinary;halted_=Halt::Ready;instructions_=adcSamples_=0;address_.reset();shaft_.reset();sram_.reset();
    }
    // Explicit, board-specific laboratory interface. A source must provide
    // current independently observed pin cycles; the normal shipped CPU
    // receives none and keeps its existing strict external boundary.
    bool attachSramPinSource(m173_661::SramPinCycle::Timing timing,
                             m173_661::SramCpuBridge::Source source){
        if(board_!=Board::M173_661||instructions_||c_.now||
           halted_!=Halt::Ready||sram_||!timing.valid()||!source)return false;
        sram_.emplace(timing,std::move(source));return true;
    }
    m173_661::SramCpuBridge::Counts sramCounts()const{
        return sram_?sram_->counts():m173_661::SramCpuBridge::Counts{};
    }
    bool observeCodeDataFromReset(){
        if(instructions_||c_.now||halted_!=Halt::Ready)return false;
        codeDataRead_.assign(65536,false);c_.seen=&codeDataRead_;return true;
    }
    bool sawCodeData(std::uint16_t address)const{
        return !codeDataRead_.empty()&&codeDataRead_[address];
    }
    bool step(){
        if(halted_!=Halt::Ready)return false;
        action_=classify();
        const auto cycles=static_cast<unsigned>(C::cycles(c_.code[c_.pc]));
        // Preflight WDT before attempting the instruction. If timeout can interrupt it,
        // no CPU/device write may be committed. Native board restart remains unqualified.
        auto next=wd_;
        if(!next.step(action_,cycles)){
            wd_=next;c_.now+=cycles;c_.reset();sync();halted_=Halt::WatchdogReset;return false;
        }
        const auto oldTime=c_.now;
        try {
            c_.step();
            if(c_.bad){halted_=Halt::CpuUnavailable;return false;}
            wd_=next;
            // Existing core accounts interrupt entry separately. No SFR write is invented.
            const auto extra=c_.now-oldTime-cycles;
            if(extra){wd_.elapse(static_cast<unsigned>(extra));if(wd_.resetActive()){
                c_.reset();sync();halted_=Halt::WatchdogReset;return false;
            }}
            sync();++instructions_;return true;
        }catch(Halt why){halted_=why;return false;}
        catch(const std::runtime_error&){halted_=Halt::CpuUnavailable;return false;}
    }
    // Seed explicitly known logical levels at current CPU machine cycle, no synthetic edge.
    bool seedShaft(bool ckp,bool cmp){
        if(board_!=Board::M173_661||halted_!=Halt::Ready||shaft_||!(c_.sfr[C::P1]&1)||!(c_.sfr[0xb0]&0x10))return false;
        shaft_=Shaft{ckp,cmp,cmp,false,c_.now,0,0};c_.line=ckp;return true;
    }
    // Source is an existing PlantHarness connector edge, with relative time
    // in model microseconds. 661 oscillator=12MHz, cycle=1us. No silent rounding,
    // out-of-order, duplicate, wrong pin or unqualified board deliveries.
    bool applyShaft(const ConnectorEdge& e){
        if(!shaft_||halted_!=Halt::Ready||!std::isfinite(e.us)||e.us<0||e.us>10'000'000'000.0)return false;
        const double whole=std::round(e.us);
        if(std::abs(whole-e.us)>1e-6||shaft_->origin>c_.now||static_cast<std::uint64_t>(whole)!=c_.now-shaft_->origin)return false;
        if(e.signal==Wire::Crank&&e.connector==67){
            if(e.high==shaft_->ckp||!(c_.sfr[C::P1]&1))return false;
            shaft_->ckp=e.high;c_.crank(e.high);++shaft_->ckpEdges;return true;
        }
        if(e.signal==Wire::Cam&&e.connector==16){
            if(e.high==shaft_->cmp||!(c_.sfr[0xb0]&0x10))return false;
            shaft_->cmp=e.high;++shaft_->cmpEdges;return true;
        }
        return false;
    }
#ifdef MOTRONIC_M43_PIN_OBSERVE
    // Test-only passive observer; does not change pin states or unknown I/O.
    void observePinChanges(std::function<void(int,bool)> observer){c_.onPin=std::move(observer);}
#endif
    std::uint64_t ckpEdges()const{return shaft_?shaft_->ckpEdges:0;}
    std::uint64_t cmpEdges()const{return shaft_?shaft_->cmpEdges:0;}
    Halt halted()const{return halted_;}
    std::uint64_t instructions()const{return instructions_;}
    std::uint64_t machineCycles()const{return c_.now;}
    std::uint64_t adcSamples()const{return adcSamples_;}
    const C& cpuState()const{return c_;}
    const Watchdog535& watchdog()const{return wd_;}
    std::optional<std::uint16_t> address()const{return address_;}
    bool imageUnchanged()const{return c_.code==image_;}
    // Oscillator phase owned explicitly by caller. No physical board waveform or B58011 effect.
    clock::Sample clockSample(std::optional<unsigned> phase)const{
        return clk_.sample(c_.sfr[C::ADCON],c_.sfr[C::P1],phase,
            halted_==Halt::WatchdogReset?clock::Mode::Reset:clock::Mode::Active);
    }
    Board board()const{return board_;}
    // The 660 photo identifies identical S700 marking, not Q700 crystal frequency.
    // CLKOUT logical phase is the CPU rule; do not assume a physical frequency on 660.
    std::optional<double> clockHz()const{return clk_.frequency(board_==Board::M173_661?std::optional<double>{12'000'000.0}:std::nullopt);}
};
}
