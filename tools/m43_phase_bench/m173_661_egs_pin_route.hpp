#pragma once
#include "m43_board_periphery.hpp"
#include "m43_661_selector_connector.hpp"

namespace motronic::m43::board661 {
// Physical connector-to-ASIC routing only. Never a CPU input or a
// threshold on an unqualified S702 input cell. 660 PCB transfer unknown.
enum class PullReference { Ground, D1003b12V };
struct EgsPinRoute {
    unsigned connector;
    unsigned s702Pin;
    unsigned seriesOhms;
    unsigned pullOhms;
    PullReference pullReference;
    bool shuntCapAtAsic;
};
inline std::optional<EgsPinRoute> egsPinRoute(Board board,unsigned connector) {
    if(board!=Board::M173_661)return {};
    switch(connector){
    case 65:return EgsPinRoute{65,35,100000,10000,PullReference::Ground,true};
    case 64:return EgsPinRoute{64,29,100000,10000,PullReference::D1003b12V,false};
    default:return {};
    }
}
// A logical HIGH/LOW here is an already observed connector level (e.g.
// pin65 external P/N). It is not propagated as a Boolean ASIC signal:
// actual ASIC voltage, clamp, threshold, polarity, and register unknown.
struct EgsConnectorObservation {
    EgsPinRoute route;
    std::optional<bool> connectorHigh;
    std::optional<double> asicVolts;
    std::optional<bool> asicLogic;
};
inline std::optional<EgsConnectorObservation> locateEgsConnector(
    Board board,unsigned connector,std::optional<bool> observedHigh) {
    auto route=egsPinRoute(board,connector);
    if(!route)return {};
    return EgsConnectorObservation{*route,observedHigh,{},{}};
}
// Consume the already-qualified connector semantics without duplicating
// the plant selector or computing a value inside S702.
inline std::optional<EgsConnectorObservation> locateSelector(
    Board board,std::optional<selector::Position> p,bool kl15) {
    return locateEgsConnector(board,65,selector::pnAtConnector(p,kl15));
}
inline std::optional<EgsConnectorObservation> locateIntervention(Board board) {
    return locateEgsConnector(board,64,selector::interventionAtConnector());
}
}
