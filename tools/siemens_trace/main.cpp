#include "bus.hpp"
#include "../ms4x_peripheral/normal_reset.hpp"
#include "sim/peripherals.hpp"
#include <fstream>
#include <iostream>
#include <iterator>
#include <sstream>

namespace trace {
struct MissingCan final : Device {
    std::string name() const override { return "CAN_boundary"; }
    Byte read8(Addr a) override { throw Halt{"CAN_READ",a}; }
    void write8(Addr a,Byte) override { throw Halt{"CAN_WRITE",a}; }
};
struct Result {
    std::string stop;
    Addr address=0,pc=0;
    std::uint64_t steps=0,cycles=0;
    unsigned flash=0,mirrored=0,adcResetReads=0;
    unsigned txWord=0,txLatch=0;
    Word addrsel2=0, adcChannels=0, lastAdc=0, readMask=0;
    unsigned adcReads=0, sampled=0;
    Stats internal,external,messages;
    std::vector<Transfer> cs3;
    bool operator==(const Result&) const = default;
};

Result run(const Bytes& image,int family,std::string mode,Word pins) {
    const bool small=family==41, late=family==43;
    const bool strict=mode=="strict", wide=mode=="ram16";
    const bool sweep=mode=="adcLow" || mode=="adcHigh" || mode=="adcRamp";
    const bool filled=mode=="cold00" || mode=="coldFF";
    const bool can=mode=="ram8" || wide || sweep || filled;
    const bool mirror=late && (can || mode=="memory");
    auto flash=std::make_shared<Flash>(image,small,mirror,can);
    auto xram=std::make_shared<Memory>("XRAM",0xe000,2048,2048);
    auto ext=std::make_shared<Memory>("CS2",late?0x40000:0xc000,wide?16384:8192,late?16384:8192);
    std::shared_ptr<Device> canBoundary=std::make_shared<MissingCan>();
    auto msg=std::make_shared<Memory>("OBJECT",0xef00,256,256,true);
    Board b;
    b.interrupts=c167_interrupts();
    b.chip_selects[0]=flash;
    if (small) {
        b.cpu=oc166::isa::Cpu::C166;
        b.clock_hz=12000000;
        b.iram_start=0xfa00;
        for(auto& cs:b.chip_selects) cs=flash;
    } else {
        b.cpu=oc166::isa::Cpu::C167;
        b.clock_hz=late?24000000:20000000;
        b.iram_start=0xf600;
        const auto r=ms4x::external_reset(2,late?198:6).value();
        b.buscon0_reset=r.buscon0;
        b.syscon_reset=r.syscon;
        b.rp0h_reset=r.rp0h;
        b.internal.push_back({0xe000,2048,Region::kXpenOnly,xram});
        if (can || mode=="memory") b.chip_selects[2]=ext;
        b.internal.push_back({0xef00,256,Region::kXpenOnly,can?msg:canBoundary});
    }
    add_c167_peripherals(b,small);
    Machine cpu(std::move(b));
    flash->cpu=&cpu;
    auto log=std::make_shared<Capture>(cpu,late?0x80000:0x10000);
    if (!small && !strict) cpu.set_chip_select(3,log);
    cpu.stop_on_unmodelled=cpu.stop_on_undefined=cpu.stop_on_reset=true;
    cpu.bus_timing=!small;
    Result result;
    auto stimulus=[&mode](unsigned ch) -> Word {
        if (mode=="adcRamp") return Word(80+51*ch);
        return mode=="adcLow"?128:896;
    };
    if (!small) {
        auto* ssc=cpu.find_device<Ssc>();
        // The core's ADDAT hook is read-only plain storage. Count actual CPU
        // reads separately from the final register and the debugger view.
        SfrHook data;
        data.readonly_mask=0xffff;
        data.read=[&](Machine&,Addr,Word v)->Word {
            ++result.adcReads;
            if (result.adcChannels && (v&1023u)) {
                if (!sweep || (v&1023u)!=stimulus(v>>12))
                    throw std::runtime_error("ADC sample does not match selected channel");
                result.readMask|=Word(1u<<(v>>12));
                result.sampled=v&1023u;
            }
            return v;
        };
        cpu.set_hook(0xfea0,data);
        ssc->reply=[&result](Word sent,Word latch)->Word {
            result.txWord=sent;
            result.txLatch=latch;
            throw Halt{"SSC_REPLY_REQUIRED",0xf0b2};
        };
        // Only the documented reset state. This is not an ADC result model.
        SfrHook resetOnly;
        resetOnly.readonly_mask=0xffff;
        resetOnly.read=[&result](Machine& m,Addr a,Word stored)->Word {
            if (stored || result.adcChannels || (m.sfr_get(0xffa0)&0x180u) || m.sfr_get(0xfea0))
                throw Halt{"ADC_STATE_REQUIRED",a};
            ++result.adcResetReads;
            return stored;
        };
        cpu.set_hook(0xf0a0,resetOnly);
    }
    cpu.reset();
    if (filled) {
        // Sensitivity experiment only, not a simulated CAN controller.
        for (Addr a=0xd080;a<0xd800;++a) flash->scratch.write8(a,mode=="coldFF"?255:0);
        flash->scratch.stats={};
    }
    if (sweep) {
        auto* adc=cpu.find_device<Adc>();
        for (int i=0;i<16;i++) adc->set_input(i,stimulus(i));
    }
    auto* ports=cpu.find_device<Ports>();
    ports->set_input(cpu,ports->find(small?"P3":"P6"),pins);
    try {
        for (unsigned i=0;i<500000;i++) {
            result.pc=cpu.pc();
            const auto con=cpu.sfr_get(0xffa0);
            if (con&0x180u) {
                result.adcChannels|=Word(1u<<(con&15u));
                if (!sweep) throw Halt{"ADC_INPUT_REQUIRED",0xffa0};
            }
            const auto reason=cpu.step();
            if (reason==Stop::None) continue;
            if (reason!=Stop::Unmodelled || cpu.unmodelled().empty())
                throw std::runtime_error("unexpected CPU stop "+std::to_string(int(reason)));
            const auto& u=cpu.unmodelled().front();
            result.address=u.address;
            result.stop=u.write?"UNMODELED_WRITE":"UNMODELED_READ";
            break;
        }
    } catch(const Halt& h) {
        result.stop=h.reason;
        result.address=h.address;
    }
    if (result.stop.empty()) throw std::runtime_error("instruction budget exhausted");
    result.lastAdc=cpu.sfr_get(0xfea0);
    result.steps=cpu.instructions();
    result.cycles=cpu.cycles();
    result.internal=small?flash->ram.stats:xram->stats;
    result.external=ext->stats;
    result.messages=small?flash->scratch.stats:msg->stats;
    result.flash=flash->reads;
    result.mirrored=flash->mirrored;
    result.addrsel2=cpu.sfr_get(reg::ADDRSEL1+2);
    result.cs3=log->events;
    return result;
}
std::string format(const Result& r) {
    std::ostringstream s;
    s<<r.stop<<','<<std::hex<<r.address<<','<<r.pc<<','<<r.addrsel2<<std::dec
     <<','<<r.steps<<','<<r.cycles<<','<<r.flash<<','<<r.mirrored<<','<<r.adcResetReads<<','<<r.adcChannels<<','<<r.lastAdc<<','<<r.adcReads<<','<<r.readMask<<','<<r.sampled;
    for(auto x:{r.internal,r.external,r.messages}) s<<','<<x.unique<<','<<x.writes<<','<<x.reads;
    s<<','<<r.txWord<<','<<r.txLatch<<','<<r.cs3.size()<<',';
    for(auto e:r.cs3) s<<std::hex<<e.address<<'/'<<e.width<<'/'<<e.value<<' ';
    auto str=s.str();
    if(str.back()==' ')str.pop_back();
    return str;
}
}
int main(int argc,char** argv) try {
    if(argc!=3) throw std::runtime_error("usage: trace MS41|MS42|MS43 image.bin");
    const std::string name=argv[1];
    int family=name=="MS41"?41:name=="MS42"?42:name=="MS43"?43:0;
    if(!family) throw std::runtime_error("unknown target");
    std::ifstream file(argv[2],std::ios::binary|std::ios::ate);
    if (!file || file.tellg()!=(family==41?262144:524288)) throw std::runtime_error("requires full image");
    file.seekg(0);
    const trace::Bytes image{std::istreambuf_iterator<char>(file),{}};
    if (image.size()!=(family==41?262144:524288) ||
        std::all_of(image.begin(),image.begin()+32768,[](auto x){return x==0xff;}) ||
        std::all_of(image.begin(),image.begin()+32768,[](auto x){return x==0;}))
        throw std::runtime_error("short read or blank prefix");
    for (std::string mode:{"strict","ports","memory","ram8","ram16","adcLow","adcHigh","adcRamp","cold00","coldFF"}) {
        if (((mode=="cold00" || mode=="coldFF") && family!=41) ||
            ((mode=="ram16" || mode=="adcLow" || mode=="adcHigh" || mode=="adcRamp") && family!=43) ||
            (family==41 && (mode=="ports" || mode=="memory"))) continue;
        std::vector<unsigned> stimuli{0u,65535u};
        if (family==41 && mode=="cold00")
            for(unsigned i=0;i<16;i++) stimuli.push_back(1u<<i);
        for (unsigned pins:stimuli) {
            const auto a=trace::run(image,family,mode,pins);
            const auto b=trace::run(image,family,mode,pins);
            if (!(a==b)) throw std::runtime_error("different cold runs");
            std::cout<<name<<','<<mode<<','<<pins<<','<<trace::format(a)<<'\n';
        }
    }
    return 0;
} catch(const std::exception& e) {std::cerr<<e.what()<<'\n';return 1;}
