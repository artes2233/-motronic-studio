#include "m43_model_shaft_trace.hpp"
#include <cassert>
#include <iostream>
using namespace motronic::m43;
static bool near(double a,double b){return std::abs(a-b)<1e-5;}
template<class F> void rejects(F f){bool ok=false;try{f();}catch(const std::invalid_argument&){ok=true;}assert(ok);}
int main(){
    // 0 -> 600 RPM in 200ms travels 360 crank degrees.
    // This is an independent model curve, never measured ECU data.
    ModelShaftTrace one({"MODEL-A",0,1000000,0},90,20);
    auto w=one.append({"MODEL-A",1,1200000,600});
    assert(std::string(w.source)=="MODEL_INTERPOLATED"&&w.run=="MODEL-A");
    assert(w.from_us==1000000&&w.to_us==1200000&&w.from_sequence==0&&w.to_sequence==1);
    assert(near(w.phase_deg,360));
    unsigned rising=0,cam=0;double previous=-1;
    for(const auto& e:w.edges){
        assert(e.us>=previous&&e.us>=0&&e.us<=200000);
        previous=e.us;
        if(e.sensor==Sensor::crank&&e.high)++rising;
        if(e.sensor==Sensor::cam&&e.high){++cam;assert(near(e.us,100000));}
    }
    assert(rising==58&&cam==1);
    // First 6-degree rising edge: angle=0.5*a*t^2, not the final RPM period.
    auto find=std::find_if(w.edges.begin(),w.edges.end(),[](auto e){return e.sensor==Sensor::crank&&e.high;});
    assert(find!=w.edges.end()&&near(find->us,std::sqrt(6./360.)*200000));
    // Same interpolated motion, four model windows.
    ModelShaftTrace split({"MODEL-B",10,0,0},90,20);
    std::vector<SensorEdge> part;
    for(unsigned i=1;i<=4;++i){
        auto x=split.append({"MODEL-B",10+i,50000*i,150.*i});
        part.insert(part.end(),x.edges.begin(),x.edges.end());
    }
    assert(part.size()==w.edges.size());
    for(size_t i=0;i<part.size();++i)assert(near(part[i].us,w.edges[i].us)&&part[i].sensor==w.edges[i].sensor&&part[i].high==w.edges[i].high);
    auto stop=one.append({"MODEL-A",2,1400000,0});
    assert(near(stop.phase_deg,0));previous=200000;
    for(auto e:stop.edges){assert(e.us>=previous&&e.us<=400000);previous=e.us;}
    std::vector<SensorEdge> decel;
    for(unsigned i=1;i<=4;++i){
        auto x=split.append({"MODEL-B",14+i,200000+50000*i,600.-150.*i});
        decel.insert(decel.end(),x.edges.begin(),x.edges.end());
    }
    assert(decel.size()==stop.edges.size());
    for(size_t i=0;i<decel.size();++i)
        assert(near(decel[i].us,stop.edges[i].us)&&decel[i].sensor==stop.edges[i].sensor&&decel[i].high==stop.edges[i].high);
    assert(one.append({"MODEL-A",3,1500000,0}).edges.empty());
    // Foreign, stale, missing sequence, long gap and invalid RPM cannot
    // advance phase or replace the accepted run.
    rejects([&]{one.append({"OTHER",4,1600000,100});});
    rejects([&]{one.append({"MODEL-A",3,1600000,100});});
    rejects([&]{one.append({"MODEL-A",5,1600000,100});});
    rejects([&]{one.append({"MODEL-A",4,1800000,100});});
    rejects([&]{one.append({"MODEL-A",4,1500000,100});});
    rejects([&]{one.append({"MODEL-A",4,1600000,NAN});});
    rejects([&]{one.append({"MODEL-A",4,1600000,-200});});
    rejects([&]{one.append({"MODEL-A",4,1600000,INFINITY});});
    auto resume=one.append({"MODEL-A",4,1600000,200});
    assert(near(resume.phase_deg,60)&&resume.from_us==1500000);
    std::cout<<"PASS model shaft acceleration/deceleration, source+run, split invariance, stop and stale/gap rejection\n";
}
