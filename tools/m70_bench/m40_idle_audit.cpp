#include <array>
#include <deque>
#include <algorithm>
#include <cmath>
#include <cstdint>
#include <fstream>
#include <functional>
#include <iomanip>
#include <iostream>
#include <map>
#include <cassert>
#include <memory>
#include <stdexcept>
#include <cstdio>
#include <sstream>
#include <string>
#include <vector>
#include <cstdlib>
#include <cstring>
using u8=uint8_t;using u16=uint16_t;using u32=uint32_t;using u64=uint64_t;
using namespace std;
static vector<u8> load_file(const string& path, size_t expect) {
    ifstream f(path, ios::binary);
    if (!f) throw runtime_error("cannot open " + path);
    vector<u8> buf((istreambuf_iterator<char>(f)), istreambuf_iterator<char>());
    if (buf.size() != expect) throw runtime_error("bad size for " + path);
    return buf;
}
static string to_hex(const vector<u8>& v) {
    ostringstream os;
    for (u8 b : v) os << hex << setw(2) << setfill('0') << static_cast<unsigned>(b);
    return os.str();
}
#include "../worker12/plant_m50.inc"
#include "../worker12/commands.inc"
#define MOTRONIC_M17_BENCH_OBSERVE
#include "../worker12/m17.inc"
// This observer captures only named idle-control quantities at verified
// instructions of the exact 520/6585 and 522/7067 images. It never writes ROM.
struct Evidence {
    unsigned targetPc,gatePc; unsigned targets=0, checks=0, inhibited=0;
    int target=-1, fineRpm=-1, threshold=-1, load=-1, minTarget=256,maxTarget=0;
    void accept(const f17::Cpu51& c){
        if(c.pc==targetPc){
            ++targets;target=c.ram[0x2f]*10;fineRpm=c.ram[0x3c]*10;
            minTarget=min(minTarget,int(c.ram[0x2f]));maxTarget=max(maxTarget,int(c.ram[0x2f]));
        }
        if(c.pc==gatePc){
            ++checks;threshold=c.sfr[f17::Cpu51::ACC];load=c.ram[0x40];
            if(threshold>=load)++inhibited;
        }
    }
    void clear(){targets=checks=inhibited=0;target=fineRpm=threshold=load=-1;minTarget=256;maxTarget=0;}
    void report(const string& stage)const{
        cout<<"IDLE_EVIDENCE stage="<<stage<<" observed_target_rpm="<<target
            <<" target_min_rpm="<<minTarget*10<<" target_max_rpm="<<maxTarget*10
            <<" fine_ecu_rpm="<<fineRpm<<" gate_threshold_raw="<<threshold
            <<" gate_load_raw="<<load<<" target_checks="<<targets
            <<" load_checks="<<checks<<" load_at_or_below_threshold="<<inhibited<<endl;
    }
};
int main(int argc,char**argv){
    if(argc!=4 || (string(argv[3])!="520"&&string(argv[3])!="522"))return 2;
    const bool b16=string(argv[3])=="522";
    const string what=b16?"m40b16,42d0,5b40,4720,48c4,17h":"m40b18,42d0,5ba0,4720,48c8,17h";
    Evidence e{b16?0x6d54u:0x6cc7u,b16?0x6e1eu:0x6d91u};
    auto bind=[&](f17::Owner& o){
        // Full image digests are pinned by the CI workflow. Verify observer
        // instruction shapes too; a different program cannot silently pass.
        const vector<u8> t={0xc3,0xe5,0x2f,0x95,0x3c,0x92,0x4c};
        const vector<u8> g={0xb5,0x40,0,0x40,2,0xd2,0x71};
        if(!equal(t.begin(),t.end(),o.c.code.begin()+e.targetPc)||
           !equal(g.begin(),g.end(),o.c.code.begin()+e.gatePc))
            throw runtime_error("unexpected idle observation entry");
        o.observeBeforeInstruction=[&](const f17::Cpu51& c){e.accept(c);};
    };
    auto original=load_file(argv[1],0x8000);
    auto mask=load_file(argv[2],0x2000);
    if(f17::idle_observation_sha256({})!="e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855" ||
       f17::idle_observation_sha256({'a','b','c'})!="ba7816bf8f01cfea414140de5dae2223b00361a396177a9cb410ff61f20015ad")
        return 1;
    f17::QualifiedIdleTarget520 guard;
    guard.configure(original,original,mask,what);
    if(guard.exact==b16||guard.rpm!=0)return 1;
    guard.invalidate();if(guard.exact||guard.rpm)return 1;
    auto unchanged=[&](const f17::Owner& o){
        return equal(mask.begin(),mask.end(),o.c.code.begin())&&
            equal(original.begin()+0x2000,original.end(),o.c.code.begin()+0x2000)&&
            equal(original.begin(),original.end(),o.c.code.begin()+0x8000);
    };
    f17::Owner o; o.init(argv[1],"",argv[2],what);bind(o);
    f17::Owner q; q.init(argv[1],"",argv[2],what);
    q.c.adc={140,197,185,65,120,95,0,1};q.crankRpm=200;q.plant.tpsPct=30;q.upto(1500*f17::Owner::Ms);q.crankRpm=3000;q.upto(3000*f17::Owner::Ms);
    double load=max<double>(1,q.c.ram[0x40]);o.flowPerGs=q.flow[140]/load/3000*o.engine.load*60.0/(2*o.engine.litres/4*f17::Air);
    o.plant.ectC=85;
    for(int i=0;i<25;++i)o.run_slot();
    o.plant.start_engine();
    for(int i=0;i<1500;++i){
        if(i==400||i==1400)e.clear();
        o.run_slot();
        if(i==449 || i==1499){
            e.report(i==449?"warm18":"warm60");
            o.frame();
            if(!b16 && (o.idleTarget.rpm==0||o.idleTarget.rpm!=e.target))return 1;
            if(b16 && o.idleTarget.rpm!=0)return 1;
        }
    }
    if(!unchanged(o)||o.resets)return 1;
    o.plant.stalled=true;o.plant.crankSeconds=o.plant.starterNm=o.plant.pedalPct=o.plant.brakeNm=0;
    for(int i=0;i<100;++i)o.run_slot();
    o.frame();
    if(o.idleTarget.rpm||o.plant.rpm||!unchanged(o)||o.resets)return 1;
    // CPU-only fixed-speed input fixture: deliberately not an engine run.
    // A/B/A on ADC0 only. Neither RPM nor target are changed between stages.
    f17::Owner fixture;fixture.init(argv[1],"",argv[2],what);bind(fixture);
    fixture.c.adc={35,198,90,56,35,95,0,1};
    fixture.crankRpm=200;fixture.upto(1500000);fixture.crankRpm=1100;fixture.upto(10000000);
    for(int stage=0;stage<3;stage++){
        fixture.c.adc[0]=stage==1?50:35;
        fixture.upto(fixture.c.now+4000000);
        e.clear();double duty=0;
        for(int i=0;i<25;++i){
            fixture.begun=fixture.c.now;fixture.lowSum=0;
            fixture.upto(fixture.begun+f17::Owner::Slot);
            if(!(fixture.c.pins1&128))fixture.lowSum+=fixture.c.now-max(fixture.lowSince,fixture.begun);
            duty+=double(fixture.lowSum)/f17::Owner::Slot/25;
        }
        e.report(string("fixture")+char('A'+stage));
        cout<<"FIXTURE_ONLY index="<<stage<<" adc_maf="<<int(fixture.c.adc[0])
            <<" adc_tps="<<int(fixture.c.adc[4])<<" closed="<<!!(fixture.c.ram[0x28]&32)
            <<" coarse_ecu_rpm="<<int(fixture.c.ram[0x3b])*40
            <<" load_raw="<<int(fixture.c.ram[0x40])<<" pwm_low_pct="<<100*duty
            <<" resets="<<fixture.resets<<" model=NOT_RUN"<<endl;
    }
    if(!unchanged(fixture)||fixture.resets)return 1;
    cout<<"PASS passive original-ROM evidence; physical=NOT_RUN"<<endl;
}
