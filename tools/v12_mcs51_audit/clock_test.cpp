#include "c515_clockout.hpp"
#include <cassert>
#include <iostream>
using namespace motronic::v12::c515;
int main(){
    unsigned tested=0;
    for(auto d: {Device::Unknown,Device::Sab80C515,Device::Sab80C535})
      for(auto mode:{Mode::Unknown,Mode::Active,Mode::Idle,Mode::PowerDown,Mode::Reset})
        for(unsigned clk=0;clk<2;++clk) for(unsigned latch=0;latch<2;++latch)
          for(unsigned phase=0;phase<14;++phase){
            auto s=ClockOut(d).sample(clk*0x40,latch*0x40,phase==13?std::nullopt:std::optional<unsigned>(phase),mode);
            Route expected=Route::Unqualified;
            if(d!=Device::Unknown&&(mode==Mode::Active||mode==Mode::Idle)){
                if(!clk)expected=Route::AlternateFunctionDisabled;
                else if(!latch)expected=Route::PortNotReleased;
                else if(phase<12)expected=Route::ClockOutput;
            }
            assert(s.route==expected);
            assert(bool(s.level)==(expected==Route::ClockOutput));
            if(s.level)assert(*s.level==(phase==4||phase==5));
            ++tested;
          }
    ClockOut c(Device::Sab80C515);
    assert(c.frequency(12'000'000)==1'000'000);
    assert(c.frequency(16'000'000)==16'000'000.0/12.0);
    assert(!c.frequency(std::nullopt)&&!c.frequency(0)&&!c.frequency(-1)&&!c.frequency(21'000'000));
    assert(!ClockOut(Device::Unknown).frequency(12'000'000));
    std::cout<<"PASS "<<tested<<" CLKOUT route/phase cases + frequency checks; standalone ideal silicon model, board UNVERIFIED\n";
}
