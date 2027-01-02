#include "normal_reset.hpp"
#include <cassert>
#include <iostream>
using namespace ms4x;
int main(){
    unsigned count=0;
    for(unsigned btyp=0;btyp<4;btyp++)for(unsigned strap=0;strap<256;strap++){
        auto r=external_reset(btyp,static_cast<std::uint8_t>(strap));assert(r);
        assert(r->buscon0==(0x0600|(btyp<<6)));
        assert((r->syscon&0x400)==0);
        assert(bool(r->syscon&0x200)==(btyp<2));
        assert(bool(r->syscon&0x80)==!(strap&1));
        assert(r->rp0h==strap);
        count++;
    }
    assert(!external_reset(4,0xff));
    std::cout<<"PASS EA-low normal reset register derivation "<<count<<" mode/strap combinations (component only)\n";
}
