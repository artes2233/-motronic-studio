#include "c167cr_adc.hpp"
#include <iostream>
using namespace me72_adc;

int main() {
    // Generic Infineon manual clock example, not measured 0261204620/7106.
    Adc adc(25000000,{5000000,5000000,0});
    adc.set_input(3,4000000);
    adc.set_input(2,1000000);
    adc.set_input(1,2500000);
    adc.set_input(0,0);
    adc.write_adcon(0x00A3); // one descending scan AN3..AN0
    std::cout<<"COMPONENT=C167CR_ADC MODEL_ONLY CPU_HZ=25000000 SOURCE=EXPLICIT_FIXTURE"
             <<" ACTUAL_ME72_CLOCK=UNKNOWN CHANNEL_WIRING=UNKNOWN ENGINE=NOT_RUN\n";
    while(adc.busy()) {
        adc.advance(194);
        const auto result=adc.read_fresh();
        if(!result)return 1;
        std::cout<<"AN="<<result->channel<<" sample_clock="<<result->sampled_clock
                 <<" complete_clock="<<result->completed_clock<<" code="<<result->code
                 <<" ADDAT="<<std::hex<<result->word()<<std::dec<<"\n";
    }
    Adc missing(25000000,{5000000,5000000,0});
    missing.write_adcon(ADST|7);
    missing.advance(1000);
    std::cout<<"MISSING_INPUT_BOUNDARY_CLOCK="<<missing.clock()
             <<" has_result="<<missing.has_unread()<<" native=NOT_RUN\n";
    return missing.stage()==Stage::InputUnavailable && missing.clock()==32 &&
           !missing.has_unread() && adc.publications()==4 ? 0:1;
}
