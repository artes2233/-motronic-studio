#include "m43_sensor_edges.hpp"
#include <cassert>
#include <iostream>
#include <algorithm>
using namespace motronic::m43;
bool near(double a,double b){return std::abs(a-b)<1e-6;}
int main(){
    SensorEdges whole(90,20);
    auto a=whole.advance(600000,200);
    std::vector<double> rises;
    unsigned cameras=0;
    for(const auto&e:a) {
        if(e.sensor==Sensor::crank && e.high)rises.push_back(e.us);
        if(e.sensor==Sensor::cam && e.high)++cameras;
    }
    assert(rises.size()==116 && cameras==1 && near(whole.phase(),0));
    unsigned gap=0;
    for(size_t i=1;i<rises.size();++i) {
        auto dt=rises[i]-rises[i-1];
        assert(near(dt,5000)||near(dt,15000));
        gap+=near(dt,15000);
    }
    assert(gap==2);
    SensorEdges chunks(90,20);std::vector<SensorEdge> b;
    for(int i=0;i<60;++i){auto x=chunks.advance(10000,200);b.insert(b.end(),x.begin(),x.end());}
    assert(a.size()==b.size());
    for(size_t i=0;i<a.size();++i){assert(near(a[i].us,b[i].us)&&a[i].sensor==b[i].sensor&&a[i].high==b[i].high);}
    assert(chunks.advance(100000,0).empty());
    chunks.faults(true,false);auto ck=chunks.advance(600000,200);
    assert(!ck.empty() && std::all_of(ck.begin(),ck.end(),[](auto e){return e.sensor==Sensor::cam;}));
    chunks.faults(false,true);auto cm=chunks.advance(600000,200);
    assert(!cm.empty() && std::all_of(cm.begin(),cm.end(),[](auto e){return e.sensor==Sensor::crank;}));
    chunks.faults(false,false);auto resumed=chunks.advance(600000,200);
    assert(resumed.size()==a.size());
    assert(near(chunks.time_us(),2500000));
    std::cout<<"PASS: 60-2 logical crank edges and one cam pulse/720 deg; dropout and recovery; chunk independence\n";
}
