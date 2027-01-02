// Exact-stock late M1.7.3 admission for the existing worker executable.
// This is the qualified ordinary CPU runtime, not a coupled engine profile.
#define MOTRONIC_M43_PIN_OBSERVE
#include "../m43_phase_bench/qualified_c535.hpp"
#undef MOTRONIC_M43_PIN_OBSERVE
#include "../m43_phase_bench/m173_port_capture.hpp"
#include "late_m173_map_bodies.hpp"

namespace late_m173 {
using Board=motronic::m43::Board;
using Q=motronic::m43::board661::QualifiedCpu535;
struct Identity { const char* board; const char* sw; Board kind; };
static optional<Identity> identify(const vector<u8>& image) {
    if(image.size()!=65536)return {};
    const string sha=f17::idle_observation_sha256(image);
    if(sha=="92307b09c3573b0b95fc925ecdabf13f4f28b5baa5565bf2eaed80a31c417daf")
        return Identity{"660","1267355934",Board::M173_660};
    if(sha=="50e30e78bf4af8ec78658d3a1c46cc979d68e56ee9a05e4c622abf59d5f0f530")
        return Identity{"661","1267358788",Board::M173_661};
    if(sha=="119440ac26873b94d871f5131676266c38193dd12895bccf5498c859e8df7a8c")
        return Identity{"661","1267358788",Board::M173_661};
    return {};
}
static const char* stopName(Q::Halt h) {
    switch(h){
    case Q::Halt::Ready:return "READY";
    case Q::Halt::ExternalWrite:return "EXTERNAL_OUTPUT_UNMODELED";
    case Q::Halt::ExternalRead:return "EXTERNAL_INPUT_UNAVAILABLE";
    case Q::Halt::RamUnavailable:return "RAM_UNAVAILABLE";
    case Q::Halt::AdcUnavailable:return "ADC_UNAVAILABLE";
    case Q::Halt::SerialUnavailable:return "SERIAL_UNAVAILABLE";
    case Q::Halt::SfrUnavailable:return "SFR_UNAVAILABLE";
    case Q::Halt::WatchdogReset:return "WATCHDOG_RESET";
    case Q::Halt::CpuUnavailable:return "CPU_UNAVAILABLE";
    }
    return "UNAVAILABLE";
}
static int run(const vector<u8>& image,const string& maskPath,const Identity& id) {
    try{
        auto mask=load_file(maskPath,8192);
        if(f17::idle_observation_sha256(mask)!="7091b4dea15a6c35b52609a3ac5db0f4f8196629f0bd2cd388b112c7e2396e62")
            throw runtime_error("unqualified mask identity");
        auto code=motronic::m43::cpu::assemble(image,mask);
        // No live ADC reference, sensor, shaft, or external device is supplied.
        auto q=make_unique<Q>(id.kind,std::move(code),motronic::m43::PlantInputs{},false);
        if(!q->observeCodeDataFromReset())throw runtime_error("map observer not armed at reset");
        const auto imageSha=f17::idle_observation_sha256(image);
        std::array<motronic::m43::board661::PortCapture,8> pins{};
        q->observePinChanges([&](int pin,bool level){
            if(pin>=1&&pin<=7)pins[pin].edge(q->machineCycles(),level);
        });
        auto portObs=[&](){
            cout<<"M173_PORT_OBS source=CPU_PIN_LATCH scope=RESET_TO_STATUS sha256="
                <<imageSha<<" board="<<id.board<<" sw="<<id.sw<<" instructions="
                <<q->instructions()<<" cycles="<<q->machineCycles();
            for(int pin:{2,3,5}){
                const auto& v=pins[pin];
                cout<<" p1"<<pin<<'=';
                if(!v.valid)cout<<"UNAVAILABLE";
                else cout<<v.changes<<'/'<<v.complete<<'/'<<v.zeroWidth<<'/'<<(!v.high?1:0);
            }
            cout<<" stop="<<stopName(q->halted())<<" engine=NOT_RUN s500=UNAVAILABLE physical_spark=UNAVAILABLE\n"<<flush;
        };
        // Separate from FRAME: this is cumulative CPU-only coverage, not an
        // online working point. No reads outside documented table bodies.
        auto reportMapReads=[&](){
            cout<<"M173_MAP_READS source=CPU_MOVC_COVERAGE scope=RESET_TO_STATUS sha256="
                <<imageSha<<" board="<<id.board<<" sw="<<id.sw<<" instructions="
                <<q->instructions()<<" cycles="<<q->machineCycles()<<" cells=";
            unsigned count=0;
            for(const auto& m:late_m173_maps::bodies)for(unsigned i=0;i<m.cells;++i)
                if(q->sawCodeData(static_cast<uint16_t>(m.first+i))){
                    if(count++)cout<<',';
                    cout<<hex<<m.first<<':'<<i<<dec; // map body HEX : zero-based cell HEX
                }
            if(!count)cout<<"NONE";
            cout<<" count="<<count<<" stop="<<stopName(q->halted())
                <<" engine=NOT_RUN live_cursor=UNAVAILABLE\n"<<flush;
        };
        auto status=[&](){
            cout<<"M173_CPU_STATUS board="<<id.board<<" sw="<<id.sw
                <<" cpu=SAB80C535 instructions="<<q->instructions()<<" cycles="<<q->machineCycles()
                <<" stop="<<stopName(q->halted())<<" adc_samples="<<q->adcSamples()
                <<" ROM="<<(q->imageUnchanged()?"UNCHANGED":"CHANGED")
                <<" clockout_hz=";
            if(auto hz=q->clockHz())cout<<*hz;else cout<<"UNAVAILABLE";
            if(auto address=q->address())cout<<" address=0x"<<hex<<*address<<dec;
            cout<<" engine=NOT_RUN source=CPU_ONLY\n"<<flush;
        };
        status();
        string text;
        while(getline(cin,text)){
            istringstream s(text);string cmd,extra;if(!(s>>cmd))continue;
            if(cmd=="STATUS" && !(s>>extra)){status();}
            else if(cmd=="M173_MAP_READS" && !(s>>extra)){reportMapReads();}
            else if(cmd=="M173_PORT_OBS" && !(s>>extra)){portObs();}
            else if(cmd=="RUN_CPU_STEPS"){
                unsigned n;
                if(!(s>>n)||n==0||n>100000||(s>>extra)){cout<<"ERR cpu_step_range\n"<<flush;continue;}
                for(unsigned i=0;i<n&&q->step();++i){}
                status();
            } else if(cmd=="BYE" || cmd=="OFF"){cout<<"BYE\n"<<flush;break;}
            else {cout<<"ERR late_m173_engine_unavailable\n"<<flush;}
        }
        return 0;
    }catch(const std::exception& e){cerr<<"ERR late_m173_image: "<<e.what()<<"\n";return 2;}
}
} // namespace late_m173
