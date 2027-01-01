#include "c535_watchdog.hpp"
#include <cassert>
#include <iostream>
using motronic::m43::board661::Watchdog535;
using A=Watchdog535::Action;
int main(){
    Watchdog535 w;
    assert(!w.wdts()&&!w.resetActive()&&w.counter()==0);
    w.elapse(100000);assert(!w.wdts()&&w.counter()==0&&w.resetCount()==0);
    assert(w.step(A::SetSwdt));assert(w.wdts()&&w.swdt()&&w.counter()==0);
    w.step(A::Ordinary);assert(w.swdt()&&w.counter()==1);
    w.step(A::Ordinary);assert(!w.swdt()&&w.counter()==2);
    w.elapse(100);w.step(A::SetSwdt);assert(w.counter()==103&&w.refreshCount()==0);
    w.step(A::SetWdt);assert(w.wdt());w.step(A::SetSwdt);
    assert(w.counter()==0&&w.refreshCount()==1&&w.wdt()&&w.swdt());
    w.step(A::Ordinary);assert(!w.wdt()&&w.swdt());
    w.step(A::Ordinary);assert(!w.swdt());
    w.step(A::SetWdt);w.step(A::Ordinary);w.step(A::SetSwdt);
    assert(w.counter()==5&&w.refreshCount()==1);
    w.step(A::SetWdt);w.step(A::SetSwdt,2);
    assert(w.counter()==8&&w.refreshCount()==1);
    w.step(A::SetWdt);w.elapse(1);w.step(A::SetSwdt);
    assert(w.counter()==11&&w.refreshCount()==1);
    w.step(A::SetWdt);w.step(A::SetSwdt);
    assert(w.counter()==0&&w.refreshCount()==2);
    w.elapse(Watchdog535::resetThreshold-1);
    assert(!w.resetActive()&&w.counter()==Watchdog535::resetThreshold-1);
    assert(!w.step(A::SetSwdt));
    assert(w.resetActive()&&w.wdts()&&w.resetCount()==1&&w.refreshCount()==2);
    for(unsigned i=0;i<3;++i){assert(!w.step(A::SetWdt));assert(w.resetActive()&&!w.wdt());}
    assert(!w.step(A::SetWdt));
    assert(!w.resetActive()&&w.wdts()&&w.counter()==0&&!w.wdt());
    w.step(A::Ordinary);assert(w.counter()==1);
    w.externalReset();assert(!w.wdts()&&!w.resetActive()&&w.counter()==0);
    w.elapse(100000);assert(w.resetCount()==1&&w.counter()==0);
    w.step(A::SetWdt);w.step(A::SetSwdt);assert(w.wdts()&&w.counter()==0&&w.refreshCount()==3);
    w.externalReset();
    bool rejected=false;try{w.step(A::Ordinary,0);}catch(const std::invalid_argument&){rejected=true;}assert(rejected);
    rejected=false;try{w.step(A::Ordinary,5);}catch(const std::invalid_argument&){rejected=true;}assert(rejected);
    std::cout<<"PASS C535 watchdog ordinary start, transient flags, consecutive refresh, invalid refresh, 65532-cycle timeout, four-cycle internal reset, retained WDTS, external reset; COMPONENT_ONLY\n";
}
