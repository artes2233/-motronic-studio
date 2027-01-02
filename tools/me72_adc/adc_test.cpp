#include "c167cr_adc.hpp"
#include <cassert>
#include <iostream>
#include <string_view>
using namespace me72_adc;

template<class F> static void rejects(F f) {
    bool rejected=false;
    try{f();}catch(const std::invalid_argument&){rejected=true;}
    catch(const std::logic_error&){rejected=true;}
    assert(rejected);
}
static Adc make(){return Adc(25000000,{5000000,5000000,0});}
static void timing_table(){
    // All ADCTC/ADSTC combinations at 10MHz satisfy 0.5..6.25MHz.
    constexpr unsigned s[4][4]={{32,64,128,256},{16,32,64,128},{128,256,512,1024},{64,128,256,512}};
    constexpr unsigned c[4][4]={{194,226,290,418},{98,114,146,210},{770,898,1154,1666},{386,450,578,834}};
    for(unsigned i=0;i<4;++i)for(unsigned j=0;j<4;++j){
        auto t=timing(std::uint16_t((i<<14)|(j<<12)),10000000);
        assert(t.sample_clocks==s[i][j]&&t.complete_clocks==c[i][j]);
    }
    assert(timing(0,25000000).complete_clocks==194);
    assert(timing(0,25000000).sample_clocks==32);
    assert(timing(0,24000000).complete_clocks==194);
    assert(timing(0x4000,12500000).divider==2); // exact upper bound
    assert(timing(0x8000,8000000).divider==16); // exact lower bound
    rejects([]{(void)timing(0x4000,12500001);});
    rejects([]{(void)timing(0x8000,7999999);});
    rejects([]{(void)timing(0x4000,25000000);});
    rejects([]{(void)timing(0,0);});
    std::cout<<"PASS 16 exact timing combinations, clock bounds, 194 clocks / 7.76us at 25MHz\n";
}
static void single_hold(){
    auto a=make();
    assert(!a.busy()&&a.adcon()==0&&a.peek_addat_word()==0&&!a.has_unread());
    assert(!a.read_fresh()); // zero reset register not fresh
    a.set_input(15,1000000);
    a.write_adcon(ADST|15);
    assert(a.adcon()==(ADST|ADBSY|15)&&!a.adcir());
    a.advance(31);
    assert(a.stage()==Stage::Sampling && !a.has_unread());
    a.set_input(15,2500000);
    a.advance(1);
    assert(a.stage()==Stage::Converting);
    a.set_input(15,5000000);
    a.advance(161);
    assert(a.clock()==193&&a.busy()&&!a.has_unread());
    a.advance(1);
    assert(a.adcon()==15&&!a.busy()&&a.adcir()&&!a.adeir());
    auto r=a.read_fresh();
    assert(r&&r->channel==15&&r->sampled_clock==32&&r->completed_clock==194);
    assert(r->code==512&&r->word()==0xf200&&a.peek_addat_word()==0xf200);
    assert(a.adcir()&&!a.read_fresh()); // software clears interrupt separately
    a.clear_requests();
    assert(!a.adcir());
    std::cout<<"PASS sample-and-hold and high channel tag, no stale conversion, separate IRQ clear\n";
}
static void scan_all_channels(){
    auto a=make();
    for(unsigned i=0;i<16;++i)a.set_input(i,std::int32_t(i)*250000);
    a.write_adcon(ADST|0x20|15);
    for(int i=15;i>=0;--i){
        a.advance(194);
        auto r=a.read_fresh();
        assert(r&&r->channel==unsigned(i)&&r->completed_clock==unsigned(16-i)*194u);
        assert(r->sampled_clock+162==r->completed_clock);
        assert(r->code==unsigned(i)*250000ull*1024/5000000);
        assert((r->word()&0x0c00)==0 && a.adcir() && !a.adeir());
        a.clear_requests();
    }
    assert(!a.busy()&&!(a.adcon()&ADST)&&a.publications()==16);
    assert(!a.read_fresh()&&a.overruns()==0);
    std::cout<<"PASS 16-channel descending single scan and exact tags\n";
}
static void continuous_overrun(){
    auto a=make();
    a.set_input(4,1000000);
    a.write_adcon(ADST|0x10|4);
    a.advance(194);
    assert(a.adcir()&&a.has_unread()&&!a.adeir());
    a.clear_requests();
    a.set_input(4,3000000);
    a.advance(194);
    assert(a.publications()==2&&a.has_unread()&&a.adcir()&&a.adeir()&&a.overruns()==1);
    auto r=a.read_fresh();
    assert(r&&r->word()==0x4266&&r->completed_clock==388);
    a.write_adcon(0x10|4); // finish current conversion then stop
    assert(a.busy()&&!(a.adcon()&ADST));
    a.advance(194);
    assert(!a.busy()&&a.publications()==3&&a.overruns()==1);
    assert(a.read_fresh()->completed_clock==582);
    std::cout<<"PASS fixed continuous overwrite + sticky overrun, stop after current conversion\n";
}
static void wait_buffer(){
    auto a=make();
    a.set_input(2,1000000);a.set_input(1,2000000);a.set_input(0,3000000);
    a.write_adcon(ADWR|ADST|0x20|2);
    a.advance(194);
    assert(a.has_unread()&&a.adcir()&&!a.adeir());
    a.clear_requests();
    a.advance(194);
    assert(a.stage()==Stage::WaitForRead&&a.busy()&&(a.adcon()&ADST));
    assert(a.publications()==1&&a.overruns()==0&&!a.adcir());
    a.advance(1400); // delay while CPU not reading
    assert(a.clock()==1788&&a.publications()==1&&!a.adeir());
    auto r=a.read_fresh();
    assert(r&&r->channel==2&&r->completed_clock==194);
    assert(a.adcir()&&a.publications()==2&&a.stage()==Stage::Sampling);
    auto buffered=a.read_fresh();
    assert(buffered&&buffered->channel==1&&buffered->completed_clock==388);
    a.advance(194);
    auto last=a.read_fresh();
    assert(last&&last->channel==0&&last->sampled_clock==1820&&last->completed_clock==1982);
    assert(!a.busy()&&a.overruns()==0&&a.publications()==3);
    // ADWR also blocks a final pending result until read, then clears busy.
    auto b=make();
    b.set_input(1,1000000);b.set_input(0,2000000);
    b.write_adcon(ADWR|ADST|0x21);
    b.advance(388);
    assert(b.stage()==Stage::WaitForRead && b.read_fresh()->channel==1);
    assert(!b.busy()&&b.read_fresh()->channel==0);
    std::cout<<"PASS ADWR temporary buffer, suspension and final-read release without loss\n";
}
static void continuous_scan_stop(){
    auto a=make();
    a.set_input(2,1000000);a.set_input(1,2000000);a.set_input(0,3000000);
    a.write_adcon(ADST|0x32);
    const unsigned expected[]={2,1,0,2,1,0};
    for(unsigned i=0;i<6;++i){
        if(i==4)a.write_adcon(0x32); // active second scan: finish including AN0
        assert(a.busy());
        a.advance(194);
        assert(a.read_fresh()->channel==expected[i]);
    }
    assert(!a.busy()&&a.publications()==6&&a.overruns()==0);
    a.advance(10000);
    assert(a.publications()==6);
    std::cout<<"PASS two scan sequences, software stop completes sequence\n";
}
static void restart_and_invalid_fields(){
    auto a=make();
    a.set_input(1,1000000);a.set_input(2,2000000);
    a.write_adcon(ADST|0x11);
    a.advance(31);
    rejects([&]{a.write_adcon(ADST|0x12);}); // explicit unsupported live field change
    assert(a.adcon()==(ADBSY|ADST|0x11));
    a.write_adcon(0x11); // request stop, but in progress
    a.write_adcon(ADST|2); // genuine 0->1 new conversion
    a.advance(194);
    auto r=a.read_fresh();
    assert(r&&r->channel==2&&r->sampled_clock==63&&r->completed_clock==225&&a.publications()==1);
    assert(!a.busy());
    rejects([&]{a.write_adcon(0x0400);});
    rejects([&]{a.write_adcon(0x0800);});
    rejects([&]{a.write_adcon(0x0040);});
    a.write_adcon(ADBSY); // read-only ADBSY cannot create conversion
    assert(!a.busy()&&a.adcon()==0);
    std::cout<<"PASS abort/restart on start rising edge, refuse unimplemented injection/live changes\n";
}
static void missing_inputs_and_rails(){
    Rails ref{5000000,5000000,0};ref.validate();
    assert(ref.code(0)==0&&ref.code(5000000)==1023&&ref.code(2500000)==512);
    assert(!ref.code(std::nullopt)&&!ref.code(-1)&&!ref.code(5000001));
    Rails offset{5000000,5000000,100000};offset.validate();
    assert(offset.code(100000)==0&&offset.code(2550000)==512);
    rejects([]{(void)Adc(0,{5000000,5000000,0});});
    rejects([]{(void)Adc(25000000,{5000000,3999999,0});});
    auto a=make();
    rejects([&]{a.set_input(16,0);});
    a.set_input(7,0);
    a.write_adcon(ADST|7);
    a.advance(194);
    auto zero=a.read_fresh();assert(zero&&zero->channel==7&&zero->code==0);
    a.clear_requests();
    a.set_input(7,std::nullopt);
    a.write_adcon(ADST|7);
    a.advance(5000);
    assert(a.stage()==Stage::InputUnavailable&&a.clock()==226&&!a.has_unread());
    assert(a.peek_addat_word()==0x7000&&!a.adcir()&&!a.adeir()&&a.publications()==1);
    rejects([&]{a.advance(1);}); rejects([&]{a.write_adcon(ADST|7);});
    auto b=make();b.set_input(1,5000001);b.write_adcon(ADST|1);b.advance(32);
    assert(b.stage()==Stage::InputUnavailable&&!b.read_fresh());
    std::cout<<"PASS zero vs missing, invalid rails/input boundary, no invented result\n";
}
static void chunk_invariance(){
    auto run=[](bool split){
        Adc a(10000000,{5000000,5000000,0});
        a.set_input(0,1234567);a.write_adcon(ADST|0x10|0x3000);
        if(split){for(unsigned i=0;i<418*4;++i)a.advance(1);}
        else a.advance(418*4);
        auto r=a.read_fresh();
        assert(r&&r->channel==0&&r->completed_clock==418*4&&a.publications()==4&&a.overruns()==3);
        return r->word();
    };
    assert(run(false)==run(true));
    std::cout<<"PASS split/bulk ticks produce identical register, time and overrun counts\n";
}

int main(){
    timing_table(); single_hold(); scan_all_channels(); continuous_overrun();
    wait_buffer(); continuous_scan_stop(); restart_and_invalid_fields();
    missing_inputs_and_rails(); chunk_invariance();
    std::cout<<"PASS 9 C167CR ADC component groups; ME72 board/engine NOT_RUN\n";
}
