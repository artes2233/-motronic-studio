// Compare the unmodified bundled generic emulator against the independent
// datasheet-based component. Only a generated stream of C166 NOPs is run,
// not a vehicle binary. No unknown device/board input is installed.
#include "c167cr_adc.hpp"
#include "sim/peripherals.hpp"
#include <cassert>
#include <iostream>
#include <vector>
using namespace oc166::sim;

static Board fixture_board(std::shared_ptr<oc166::sim::Adc> adc) {
    // Verified C166 ISA NOP opcode CC 00, no branch, memory access or ECU code.
    std::vector<std::uint8_t> code(4096,0);
    for(std::size_t i=0;i<code.size();i+=2)code[i]=0xcc;
    auto board=simple_board(std::move(code));
    board.clock_hz=25000000;
    board.devices.push_back(adc);
    return board;
}
struct Fixture {
    std::shared_ptr<oc166::sim::Adc> adc=std::make_shared<oc166::sim::Adc>();
    Machine cpu;
    Fixture():cpu(fixture_board(adc)){
        cpu.stop_on_undefined=true;cpu.stop_on_unmodelled=true;
        cpu.reset();
        assert(cpu.pc()==0 && cpu.cycles()==0);
    }
    void to(std::uint64_t target){
        while(cpu.cycles()<target){
            assert(cpu.instructions()<1000);
            assert(cpu.step()==Stop::None);
        }
        assert(cpu.cycles()==target && cpu.unmodelled().empty());
    }
};
using namespace me72_adc;
int main(){
    {
        Fixture old;
        me72_adc::Adc spec(25000000,{5000000,5000000,0});
        old.adc->set_input(2,512);spec.set_input(2,2500000);
        old.cpu.write16(ADCON_ADDR,ADST|2);spec.write_adcon(ADST|2);
        old.to(194);spec.advance(194);
        assert(old.cpu.sfr_peek(ADCON_ADDR)&ADBSY);
        const auto known=spec.read_fresh();
        assert(known&&known->word()==0x2200&&known->completed_clock==194);
        old.to(250);
        assert(!(old.cpu.sfr_peek(ADCON_ADDR)&ADBSY));
        assert(old.cpu.sfr_peek(ADDAT_ADDR)==0x2200);
        std::cout<<"OBSERVED legacy constant conversion 250 cycles vs documented component 194 cycles\n";
    }
    {
        Fixture old;
        me72_adc::Adc spec(25000000,{5000000,5000000,0});
        old.adc->set_input(2,512);spec.set_input(2,2500000);
        old.cpu.write16(ADCON_ADDR,ADST|2);spec.write_adcon(ADST|2);
        old.to(32);spec.advance(32);
        old.adc->set_input(2,1023);spec.set_input(2,5000000);
        old.to(250);spec.advance(218);
        assert(old.cpu.sfr_peek(ADDAT_ADDR)==0x23ff);
        assert(spec.read_fresh()->word()==0x2200);
        std::cout<<"OBSERVED legacy late input used 1023 vs held sample 512\n";
    }
    {
        Fixture old;
        me72_adc::Adc spec(25000000,{5000000,5000000,0});
        old.adc->set_input(1,512);old.adc->set_input(0,0);
        spec.set_input(1,2500000);spec.set_input(0,0);
        old.cpu.write16(ADCON_ADDR,ADWR|ADST|0x21);
        spec.write_adcon(ADWR|ADST|0x21);
        old.to(500);spec.advance(500);
        assert(!(old.cpu.sfr_peek(ADCON_ADDR)&ADBSY));
        assert(old.cpu.sfr_peek(ADDAT_ADDR)==0); // overwritten despite wait bit
        assert(spec.stage()==Stage::WaitForRead&&spec.peek_addat_word()==0x1200);
        assert(spec.read_fresh()->word()==0x1200);
        assert(spec.read_fresh()->word()==0);
        std::cout<<"OBSERVED legacy ADWR does not retain unread result; component preserves both\n";
    }
    {
        Fixture old;
        me72_adc::Adc spec(25000000,{5000000,5000000,0});
        // No explicit channel input provided to either model.
        old.cpu.write16(ADCON_ADDR,ADST|7);spec.write_adcon(ADST|7);
        old.to(250);spec.advance(250);
        assert(old.cpu.sfr_peek(ADDAT_ADDR)==0x7200);
        assert(spec.stage()==Stage::InputUnavailable&&spec.clock()==32&&!spec.read_fresh());
        std::cout<<"OBSERVED legacy defaults unknown input to 512; component stops at unknown input\n";
    }
    std::cout<<"PASS 4 observed generic legacy differences; generated NOP only; ME72 engine NOT_RUN\n";
}
