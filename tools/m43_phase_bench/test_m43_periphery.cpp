#include "m43_cpu.hpp"
#include "m43_board_periphery.hpp"
#include <cassert>
#include <iostream>
#include <set>
using namespace motronic::m43;
using namespace motronic::m43::cpu;
static unsigned checkChip(){
    Sram6264 c;c.rails(true,true);unsigned n=0;
    assert(c.read(13,false,true,false,true).state==Sram6264::ReadState::Unknown);++n;
    for(unsigned a=0;a<c.capacity;++a){assert(c.write(a,false,true,false,u8((a*17)^(a>>8))));++n;}
    for(unsigned a=0;a<c.capacity;++a){
        auto r=c.read(a,false,true,false,true);assert(r.value==u8((a*17)^(a>>8)));++n;
    }
    for(unsigned i=0;i<16;++i){
        bool cs1=i&1,cs2=i&2,oe=i&4,we=i&8;
        auto r=c.read(7,cs1,cs2,oe,we);
        assert((r.state==Sram6264::ReadState::Driven)==(!cs1&&cs2&&!oe&&we));
        auto w=c.write(7,cs1,cs2,we,0xA5);
        assert(w==(!cs1&&cs2&&!we));n+=2;
    }
    c.rails(false,true);assert(c.read(7,false,true,false,true).state==Sram6264::ReadState::Floating);
    assert(!c.write(7,false,true,false,0));c.rails(true,true);assert(c.read(7,false,true,false,true).value==0xA5);
    c.rails(false,false);c.rails(true,true);assert(c.read(7,false,true,false,true).state==Sram6264::ReadState::Unknown);n+=4;
    bool bad=false;try{c.read(8192,false,true,false,true);}catch(const std::out_of_range&){bad=true;}assert(bad);++n;
    return n;
}
static unsigned checkHarness(){
    unsigned n=0;
    for(auto b:{Board::M173_660,Board::M173_661}){
        PlantHarness h(b,120,30);
        assert(connectorPin(b,Wire::Cam)==16&&connectorPin(b,Wire::CamGround)==44); // distinct signal and return
        PlantInputs s;s.relayPowered=true;s.ignition=true;s.ectC=80;s.iatC=20;s.vafV=1.3;s.lambdaV=0.8;
        auto f=h.sample(s);
        auto val=[&](Wire w){for(auto x:f)if(x.signal==w)return x;throw std::runtime_error("missing");};
        assert(val(Wire::Tps).connector==12&&val(Wire::Tps).value==0.5);
        assert(val(Wire::Ect).value==323&&val(Wire::Iat).value==2500&&val(Wire::Ect).connector==78&&val(Wire::Iat).connector==77);
        assert(val(Wire::Lambda).value==0.8&&val(Wire::Knock12).value==std::nullopt&&val(Wire::Vaf).value==1.3);
        s.tpsPct=100;s.ectFault=true;s.acRequest=true;s.acPressure=false;f=h.sample(s);
        assert(val(Wire::Tps).value==4.5&&val(Wire::Ect).value==std::nullopt&&val(Wire::Iat).value==2500);
        assert(val(Wire::AcRequest).value==1&&val(Wire::AcPressure).value==0);
        s.tpsFault=true;f=h.sample(s);assert(!val(Wire::Tps).value);
        auto es=h.step(600000,200);unsigned crank=0,cam=0;
        for(auto e:es){if(e.high){if(e.signal==Wire::Crank){assert(e.connector==67);++crank;}else{assert(e.connector==16);++cam;}}}
        assert(crank==116&&cam==1);h.sensorFaults(true,false);es=h.step(600000,200);
        for(auto e:es)assert(e.signal==Wire::Cam);
        ConnectorOutputs o(b);std::set<unsigned> used;
        constexpr unsigned inj[]={32,3,31,4},coil[]={25,52,24,51};
        for(unsigned i=0;i<4;++i){
            auto ip=*connectorPin(b,injectors[i]),cp=*connectorPin(b,coils[i]);
            assert(ip==inj[i]&&cp==coil[i]&&used.insert(ip).second&&used.insert(cp).second);
            const auto time=10000*i;
            assert(o.observe(ip,true,time,800));assert(o.observe(ip,false,time+2000));
            assert(o.observe(cp,true,time+2500));assert(o.observe(cp,false,time+5000));n+=5;
        }
        assert(o.observe(2,true,50000)&&o.observe(29,false,50001));
        assert(o.idle()[0]==true&&o.idle()[1]==false);
        auto x=o.snapshot(50002);for(auto ch:x.cylinder){assert(ch.injections==1&&ch.effective_us==1200&&ch.sparks==1&&ch.coil_us==2500);++n;}
        assert(!o.observe(100,true,50003));n+=9;
        const std::array<Wire,7> aux{Wire::Pump,Wire::MainRelay,Wire::Purge,Wire::O2Heater,Wire::Disa,Wire::Fan,Wire::AcCut};
        TimeUs at=51000;for(auto w:aux){
            assert(!o.auxiliary(w).has_value());auto pin=*connectorPin(b,w);
            assert(o.observe(pin,true,at++)&&o.auxiliary(w)==true);
            assert(o.observe(pin,false,at++)&&o.auxiliary(w)==false);++n;
        }
    }
    PlantHarness old(Board::Late277,120,30);for(auto v:old.sample(PlantInputs{}))assert(!v.connector);
    ConnectorOutputs oldOut(Board::Late277);assert(!oldOut.observe(32,true,100));++n;
    bool bad=false;PlantInputs s;s.batteryV=std::nan("");try{old.sample(s);}catch(const std::invalid_argument&){bad=true;}assert(bad);++n;
    return n;
}
static void checkCpuChip(){
    vector<u8> rom(65536,0), mask(8192,0);
    const vector<u8> program={0x90,0,0x10,0x74,0x25,0xf0,0xe0,0x90,0,0x11,0xe0};
    std::copy(program.begin(),program.end(),rom.begin());std::copy(rom.begin(),rom.begin()+8192,mask.begin());
    Session s(rom,mask,true);auto r=s.run(50);
    assert(r.reason==Stop::UnknownSramByte&&r.sramWrites==1&&r.sramReads==2&&r.imageUnchanged);
    s.powerCycle();auto b=s.run(50);assert(b.reason==r.reason&&b.instructions==r.instructions&&b.sramWrites==1&&b.sramReads==2);
}
int main(int argc,char**argv){
    auto n=checkChip(),m=checkHarness();checkCpuChip();
    std::cout<<"PASS SRAM "<<n<<" checks, connector "<<m<<" checks, CPU SRAM lifecycle PASS\n";
    if(argc==3){
        Session s(readFile(argv[1]),readFile(argv[2]),true);auto r=s.run(100000);s.powerCycle();auto repeat=s.run(100000);
        assert(r.reason==repeat.reason&&r.instructions==repeat.instructions&&r.machineCycles==repeat.machineCycles
            &&r.sramReads==repeat.sramReads&&r.sramWrites==repeat.sramWrites&&r.imageUnchanged&&repeat.imageUnchanged);
        std::cout<<"candidate_cpu_sram steps="<<r.instructions<<" cycles="<<r.machineCycles<<" reads="<<r.sramReads<<" writes="<<r.sramWrites
            <<" stop="<<name(r.reason)<<" ROM=UNCHANGED engine=NOT_RUN\n";
    }
}
