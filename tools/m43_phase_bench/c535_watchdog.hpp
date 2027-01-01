#pragma once
#include <cstdint>
#include <stdexcept>
namespace motronic::m43::board661 {
// SAB 80(C)515/535 User's Manual, Siemens/Infineon, pp.105-106.
// Independent ordinary watchdog; not connected to firmware/core timing or board reset wiring.
// Convention: SFR set is committed at the end of an instruction. Machine-cycle granularity.
class Watchdog535 {
public:
    enum class Action { Ordinary, SetWdt, SetSwdt };
    static constexpr unsigned resetThreshold=0xFFFC,resetCycles=4;
private:
    bool running_=false, previousWdt_=false;
    unsigned count_=0, resetLeft_=0, wdtLeft_=0, swdtLeft_=0;
    std::uint64_t resetCount_=0,refreshCount_=0;
    bool tick(){
        if(wdtLeft_)--wdtLeft_;
        if(swdtLeft_)--swdtLeft_;
        if(resetLeft_){if(!--resetLeft_)count_=0;return true;}
        if(running_&&++count_==resetThreshold){
            resetLeft_=resetCycles;wdtLeft_=swdtLeft_=0;previousWdt_=false;
            ++resetCount_;return true;
        }
        return false;
    }
public:
    // External reset disables and clears WDT; internal timeout does not disable.
    void externalReset(){running_=previousWdt_=false;count_=resetLeft_=wdtLeft_=swdtLeft_=0;}
    bool wdts()const{return running_;} // IP0.6 read-only
    bool wdt()const{return wdtLeft_!=0;}
    bool swdt()const{return swdtLeft_!=0;}
    bool resetActive()const{return resetLeft_!=0;}
    unsigned counter()const{return count_;}
    std::uint64_t resetCount()const{return resetCount_;}
    std::uint64_t refreshCount()const{return refreshCount_;}
    // Return false when reset interrupts the instruction. No write then commits.
    bool step(Action op,unsigned cycles=1){
        if(cycles<1||cycles>4)throw std::invalid_argument("instruction cycle range");
        const bool nextRefresh=previousWdt_&&op==Action::SetSwdt&&cycles==1&&wdtLeft_>1;
        bool interrupted=false;
        for(unsigned i=0;i<cycles;++i)interrupted|=tick();
        if(interrupted){previousWdt_=false;return false;}
        previousWdt_=op==Action::SetWdt;
        if(op==Action::SetWdt)wdtLeft_=2;
        if(op==Action::SetSwdt){
            swdtLeft_=2;
            if(!running_)running_=true;
            if(nextRefresh){count_=0;++refreshCount_;}
        }
        return true;
    }
    // Explicit elapsed machine cycles, no hidden register writes or refresh.
    // An intervening cycle interval is not a consecutive instruction.
    void elapse(unsigned cycles){if(cycles)previousWdt_=false;while(cycles--)tick();}
};
}
