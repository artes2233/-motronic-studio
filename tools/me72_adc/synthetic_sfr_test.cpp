// Opt-in device adapter scoped to this bounded synthetic NOP fixture.
// Not installed by openc166, not a constructor/entry for vehicle ROMs.
// The input channel values live here and no unknown pin value is substituted.
#include "c167cr_adc.hpp"
#include "sim/machine.hpp"
#include <cassert>
#include <iostream>
using namespace oc166::sim;
using namespace me72_adc;

namespace {
constexpr Addr ADCIC=0xff98, ADEIC=0xff9a;
struct MissingFixtureInput {};
class FixtureAdc final : public Device {
    static constexpr unsigned hz=25000000;
    static constexpr Rails rails{5000000,5000000,0};
    std::array<std::optional<std::int32_t>,16> inputs_{};
    me72_adc::Adc adc_{hz,rails};
    Machine* machine_=nullptr;
    std::uint64_t reset_epoch_=0, delivered_=0, overrun_=0;
    void update_registers(Machine& m) {
        m.sfr_set(ADCON_ADDR,adc_.adcon());
        m.sfr_set(ADDAT_ADDR,adc_.peek_addat_word());
        // Counter differences, not sticky flags, trigger a new request;
        // CPU may clear ADCIR/ADEIR independently of the model.
        if(adc_.publications()!=delivered_)m.request_interrupt(ADCIC);
        if(adc_.overruns()!=overrun_)m.request_interrupt(ADEIC);
        delivered_=adc_.publications();overrun_=adc_.overruns();
    }
    void rearm(Machine& m) {
        m.cancel(*this,0);
        if(const auto t=adc_.next_deadline()){
            const auto now=m.cycles()-reset_epoch_;
            if(*t<=now)throw std::logic_error("fixture ADC deadline not in future");
            m.schedule(*this,*t-now,0);
        }
    }
    void synchronize(Machine& m) {
        const auto now=m.cycles()-reset_epoch_;
        if(now<adc_.clock())throw std::logic_error("fixture clock moved backwards");
        if(adc_.stage()!=Stage::InputUnavailable)adc_.advance(now-adc_.clock());
        if(adc_.stage()==Stage::InputUnavailable){
            m.cancel(*this,0);
            throw MissingFixtureInput{};
        }
        update_registers(m);
        rearm(m);
    }
    void write_con(Machine& m,std::uint16_t value){
        synchronize(m);
        try{adc_.write_adcon(value);}
        catch(...){update_registers(m);rearm(m);throw;}
        update_registers(m);rearm(m);
    }
public:
    std::string name() const override {return "explicit synthetic C167CR ADC fixture";}
    std::uint8_t read8(Addr) override {throw std::logic_error("not an external bus device");}
    void write8(Addr,std::uint8_t) override {throw std::logic_error("not an external bus device");}
    void attach(Machine& m) override {
        if(m.board().name!="explicit ADC NOP fixture" || m.board().clock_hz!=hz ||
           m.board().cpu!=oc166::isa::Cpu::C167)
            throw std::logic_error("this adapter is only for the synthetic fixture");
        machine_=&m;
        SfrHook con;
        con.readonly_mask=ADBSY;
        con.write=[this](Machine& mm,Addr,std::uint16_t,std::uint16_t value){write_con(mm,value);};
        con.poke=[this](Machine& mm,Addr,std::uint16_t value){write_con(mm,value);};
        con.read=[this](Machine& mm,Addr,std::uint16_t){synchronize(mm);return adc_.adcon();};
        con.peek=[this](Machine&,Addr){return adc_.adcon();};
        m.set_hook(ADCON_ADDR,con);
        SfrHook dat;
        dat.readonly_mask=0xffff;
        dat.read=[this](Machine& mm,Addr,std::uint16_t){
            synchronize(mm);
            const auto previous=adc_.peek_addat_word();
            (void)adc_.read_fresh(); // clears only unread provenance, may publish pending
            update_registers(mm);rearm(mm);
            return previous;
        };
        dat.peek=[this](Machine&,Addr){return adc_.peek_addat_word();};
        m.set_hook(ADDAT_ADDR,dat);
    }
    void reset(bool) override {
        reset_epoch_=machine_->cycles();
        adc_=me72_adc::Adc(hz,rails);
        // Fixture input is outside the component; an explicit assignment survives
        // a model reset, undefined inputs remain absent, not initialized to 512.
        for(unsigned i=0;i<inputs_.size();++i)adc_.set_input(i,inputs_[i]);
        delivered_=overrun_=0;
        update_registers(*machine_);rearm(*machine_);
    }
    void event(Machine& m,std::uint32_t tag) override {
        if(tag!=0)throw std::logic_error("unknown fixture event");
        synchronize(m);
    }
    void supply(unsigned channel,std::optional<std::int32_t> input_uv){
        if(channel>=inputs_.size())throw std::invalid_argument("invalid channel");
        synchronize(*machine_);
        inputs_[channel]=input_uv;
        adc_.set_input(channel,input_uv);
    }
    const me72_adc::Adc& component()const{return adc_;}
    // Native debugger snapshots are not qualified for this fixture:
    // fail instead of restoring incomplete peripheral state.
    void save(StateWriter&)const override {throw std::logic_error("fixture snapshot unsupported");}
    void load(StateReader&)override {throw std::logic_error("fixture snapshot unsupported");}
};
Board board(std::shared_ptr<FixtureAdc> adc){
    std::vector<std::uint8_t> code(4096,0);
    for(std::size_t i=0;i<code.size();i+=2)code[i]=0xcc; // only known NOP
    auto b=simple_board(std::move(code));b.name="explicit ADC NOP fixture";b.clock_hz=25000000;
    b.devices.push_back(adc);
    return b;
}
struct Fixture {
    std::shared_ptr<FixtureAdc> adc=std::make_shared<FixtureAdc>();
    Machine cpu;
    Fixture():cpu(board(adc)){
        cpu.stop_on_unmodelled=true;cpu.stop_on_undefined=true;
        assert(cpu.pc()==0&&cpu.cycles()==0);
    }
    void to(std::uint64_t t){
        while(cpu.cycles()<t){
            assert(cpu.instructions()<1000);
            assert(cpu.step()==Stop::None);
        }
        assert(cpu.cycles()==t&&cpu.unmodelled().empty());
    }
};
}

int main(){
    {
        Fixture f;
        f.adc->supply(15,1000000);
        f.cpu.write16(ADCON_ADDR,ADST|15);
        assert(f.cpu.read16(ADCON_ADDR)==(ADST|ADBSY|15));
        f.to(30);f.adc->supply(15,2500000);
        f.to(32);f.adc->supply(15,5000000);
        f.to(192);assert(!(f.cpu.sfr_peek(ADCIC)&0x80));
        f.to(194);
        assert(f.cpu.read16(ADCON_ADDR)==15 && (f.cpu.sfr_peek(ADCIC)&0x80));
        assert(f.cpu.sfr_peek(ADDAT_ADDR)==0xf200&&f.adc->component().has_unread());
        assert(f.cpu.read16(ADDAT_ADDR)==0xf200&&!f.adc->component().has_unread());
        f.cpu.write16(ADCIC,0);
        f.to(220);assert(!(f.cpu.sfr_peek(ADCIC)&0x80));
        assert(f.adc->component().publications()==1);
        std::cout<<"PASS scheduled SFR sample-hold, exact result clock194, peek no consumption, read consumes\n";
    }
    {
        Fixture f;
        f.adc->supply(1,2500000);f.adc->supply(0,0);
        f.cpu.write16(ADCON_ADDR,ADWR|ADST|0x21);
        f.to(194);assert(f.cpu.sfr_peek(ADDAT_ADDR)==0x1200);
        f.cpu.write16(ADCIC,0);
        f.to(600);
        assert(f.adc->component().stage()==Stage::WaitForRead);
        assert(!(f.cpu.sfr_peek(ADCIC)&0x80)&&!(f.cpu.sfr_peek(ADEIC)&0x80));
        assert(f.cpu.sfr_peek(ADDAT_ADDR)==0x1200);
        assert(f.cpu.read16(ADDAT_ADDR)==0x1200&&(f.cpu.sfr_peek(ADCIC)&0x80));
        assert(f.cpu.read16(ADDAT_ADDR)==0&&!(f.cpu.read16(ADCON_ADDR)&ADBSY));
        assert(f.adc->component().publications()==2);
        std::cout<<"PASS scheduled ADWR pending result and completion IRQ after CPU read\n";
    }
    {
        Fixture f;
        f.adc->supply(1,1000000);f.adc->supply(0,2000000);
        f.cpu.write16(ADCON_ADDR,ADST|0x21);
        f.to(388);
        assert(f.cpu.sfr_peek(ADEIC)&0x80);
        assert(f.cpu.read16(ADDAT_ADDR)==409&&f.adc->component().overruns()==1);
        f.cpu.reset();
        assert(f.cpu.sfr_peek(ADDAT_ADDR)==0&&f.adc->component().publications()==0);
        f.cpu.write16(ADCON_ADDR,ADST|1);
        f.to(194);assert(f.cpu.read16(ADDAT_ADDR)==0x10cc);
        std::cout<<"PASS scheduled overrun sets ADEIR, reset clears results and preserves explicit input\n";
    }
    {
        Fixture f;f.cpu.write16(ADCON_ADDR,ADST|7);
        bool stopped=false;
        try{f.to(194);}catch(MissingFixtureInput){stopped=true;}
        assert(stopped&&f.adc->component().clock()==32&&!f.adc->component().has_unread());
        assert(f.cpu.cycles()==32&&f.cpu.sfr_peek(ADDAT_ADDR)==0);
        std::cout<<"PASS unknown ADC source stops fixture at exact sampling deadline32 without result\n";
    }
    std::cout<<"PASS 4 opt-in C167CR ADC SFR scheduler groups, no vehicle code and no default worker changes\n";
}
