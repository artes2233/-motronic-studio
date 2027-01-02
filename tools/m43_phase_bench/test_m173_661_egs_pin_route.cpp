#include "m173_661_egs_pin_route.hpp"
#include <cassert>
#include <iostream>
using namespace motronic::m43;
using namespace motronic::m43::board661;
int main(){
    for(auto high:{std::optional<bool>{true},std::optional<bool>{false},std::optional<bool>{}}){
        const auto pn=locateEgsConnector(Board::M173_661,65,high);
        assert(pn&&pn->connectorHigh==high&&pn->route.s702Pin==35);
        assert(pn->route.seriesOhms==100000&&pn->route.pullOhms==10000&&
               pn->route.pullReference==PullReference::Ground&&pn->route.shuntCapAtAsic);
        assert(!pn->asicVolts&&!pn->asicLogic);
        const auto intervention=locateEgsConnector(Board::M173_661,64,high);
        assert(intervention&&intervention->connectorHigh==high&&intervention->route.s702Pin==29);
        assert(intervention->route.seriesOhms==100000&&intervention->route.pullOhms==10000&&
               intervention->route.pullReference==PullReference::D1003b12V&&!intervention->route.shuntCapAtAsic);
        assert(!intervention->asicVolts&&!intervention->asicLogic);
        assert(!locateEgsConnector(Board::M173_660,65,high));
        assert(!locateEgsConnector(Board::Late277,64,high));
        assert(!locateEgsConnector(Board::M173_661,67,high));
    }
    std::cout<<"PASS 661 physical EGS connector routes and unknown ASIC levels; no CPU binding\n";
}
