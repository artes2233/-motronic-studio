#pragma once
#include "m43_cpu.hpp"
#include "m173_661_pcb.hpp"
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
    void bind(){
        c_.standard_timer01=true;c_.timed_adc=true;
        c_.filterSfrWrite=[this](auto a,auto v){return filter(a,v);};
        c_.onOut=[this](auto a,auto){stopAt(Halt::ExternalWrite,a);};
        c_.onIn=[this](auto a)->std::uint8_t{stopAt(Halt::ExternalRead,a);};
        c_.onRamWrite=[this](auto a,auto){stopAt(Halt::RamUnavailable,a);};
        c_.onRamRead=[this](auto a)->std::uint8_t{stopAt(Halt::RamUnavailable,a);};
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
        c_=C{};wd_=Watchdog535{};c_.code=image_;bind();c_.reset();sync();
        action_=A::Ordinary;halted_=Halt::Ready;instructions_=adcSamples_=0;address_.reset();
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
