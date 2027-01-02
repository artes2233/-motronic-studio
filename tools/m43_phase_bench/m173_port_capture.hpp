#pragma once
#include <cstdint>
namespace motronic::m43::board661 {
// CPU pin-latch observation, not a driver output, crank or start authorization.
// Initial high is the core reset level; preserve zero-width and incomplete LOWs.
// Reused from the passive_port_edges.cpp accounting on 79288a83.
struct PortCapture {
    bool high=true, valid=true;
    uint64_t changes=0, complete=0, zeroWidth=0, lowAt=0, last=0;
    void edge(uint64_t now,bool level){
        if(!valid)return;
        if(level==high || now<last){valid=false;return;}
        last=now;high=level;++changes;
        if(!high)lowAt=now;
        else if(now>lowAt)++complete;
        else ++zeroWidth;
    }
};
}
