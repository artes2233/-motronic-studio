#include "m43_phase.hpp"
#include <cassert>
#include <iostream>
#include <cmath>
using namespace motronic::m43;
static void near(double a,double b){assert(std::abs(a-b)<1e-8);}
template<class F> void rejects(F f){bool failed=false;try{f();}catch(const std::exception&){failed=true;}assert(failed);}
int main(){
    Phase p;
    for(int c:firing_order){
        near(p.cylinder_phase(c),0);
        p.advance(10000,3000); // 180 degrees at 3000 rpm
    }
    near(p.cycle(),0);near(p.cam_degrees(),0);
    p.advance(20000,3000); near(p.cycle(),360);near(p.cam_degrees(),180);
    p.advance(10000,0);near(p.cycle(),360);
    rejects([&]{p.advance(1,-1);});
    rejects([&]{p.advance(1,NAN);});
    std::cout<<"PASS phase: 720 degrees, 1-3-4-2, cam half-speed, stopped RPM\n";

    ObservedOutputs o;
    const std::array<TimeUs,4> widths{2200,3100,1800,2700};
    for(unsigned n=0;n<4;++n){
        int c=firing_order[n];TimeUs t=n*10000;
        o.injector(c,true,t,800);o.injector(c,false,t+widths[index(c)]);
        o.coil(c,true,t+5000);o.coil(c,false,t+7500);
    }
    auto s=o.close_window(40000);
    for(int c=1;c<=4;++c){
        const auto a=s.cylinder[index(c)];
        assert(a.injections==1&&a.sparks==1);
        assert(a.injector_us==widths[index(c)]&&a.effective_us==widths[index(c)]-800);
        assert(a.coil_us==2500&&!a.injector_open&&!a.coil_charged);
    }
    std::cout<<"PASS 4 independent injector/coil channels, individual durations and dead time\n";

    o.injector(3,true,41000,700);
    o.coil(1,true,41500);
    s=o.close_window(42000);
    assert(s.cylinder[2].injector_open&&s.cylinder[2].injections==0);
    assert(s.cylinder[0].coil_charged&&s.cylinder[0].sparks==0);
    o.injector(3,false,43000);
    o.coil(1,false,44000);
    s=o.close_window(45000);
    assert(s.cylinder[2].injector_us==2000&&s.cylinder[2].effective_us==1300);
    assert(s.cylinder[0].coil_us==2500&&s.cylinder[0].sparks==1);
    s=o.close_window(50000);
    for(auto a:s.cylinder) assert(a.injections==0&&a.sparks==0&&a.effective_us==0);
    std::cout<<"PASS window crossing: no truncated or duplicated pulses; zero when no outputs\n";

    rejects([&]{o.injector(0,true,51000);});
    rejects([&]{o.coil(5,true,51000);});
    rejects([&]{o.injector(1,false,51000);});
    rejects([&]{o.coil(1,false,51000);});
    rejects([&]{o.injector(1,true,49999);});
    o.injector(1,true,51000,1000);
    rejects([&]{o.injector(1,true,51001);});
    rejects([&]{o.injector(1,false,51000);});
    o.injector(1,false,51500);
    s=o.close_window(52000);
    assert(s.cylinder[0].injections==1&&s.cylinder[0].effective_us==0);
    std::cout<<"PASS invalid input rejection and below-dead-time pulse\n";
}
