#include "m173_661_ignition_feedback.hpp"
#include <cassert>
#include <iostream>
#include <limits>
using namespace motronic::m43;
using namespace motronic::m43::board661;
int main(){
    for(unsigned c=0;c<4;c++)assert(connectorPin(Board::M173_661,coils[c])==IgnFeedbackPins::coilConnectorPins[c]);
    assert(IgnFeedbackPins::cpuFaultPin==6&&IgnFeedbackPins::cpuRearmPin==23);
    S510Inputs input{5.0,12.0,0.0,{12.,12.,12.,12.}};
    IgnitionFeedbackS510 model(Board::M173_661);
    assert(model.observe(input).collector==Collector::Unknown); // no invented power-on latch
    input.rearmV=5;
    auto a=model.observe(input);
    assert(a.collector==Collector::Released&&a.nodes&&a.nodes->primarySenseV==0&&a.nodes->rearmSink);
    assert(std::abs(a.nodes->referenceV-2.579606717930823)<1e-12);
    assert(std::abs(a.nodes->outputV-3.9626885933989233)<1e-12);
    input.rearmV=0;
    auto base=model.observe(input);
    assert(base.collector==Collector::Released&&base.nodes);
    assert(std::abs(base.nodes->primarySenseV-1.6009943202919579)<1e-12);
    for(unsigned cyl=0;cyl<4;cyl++){
        input.primaryV[cyl]=190.0;
        assert(model.observe(input).collector==Collector::Released);
        input.primaryV[cyl]=220.0;
        auto spike=model.observe(input);
        assert(spike.collector==Collector::SinkingLow&&spike.nodes&&spike.nodes->outputV==0);
        assert(std::abs(spike.nodes->referenceV-1.1153038821496326)<1e-12);
        input.primaryV[cyl]=12.;
        assert(model.observe(input).collector==Collector::SinkingLow); // retained
        input.rearmV=5.;
        assert(model.observe(input).collector==Collector::Released);
        input.rearmV=0.;
        assert(model.observe(input).collector==Collector::Released);
    }
    input.primaryV[0].reset();
    assert(model.observe(input).collector==Collector::Unknown);
    input.primaryV[0]=12.;
    assert(model.observe(input).collector==Collector::Unknown); // missing interval lost state
    input.rearmV=5.;
    assert(model.observe(input).collector==Collector::Released);
    model.invalidate();input.rearmV=0.;
    assert(model.observe(input).collector==Collector::Unknown);
    input.rearmV=std::numeric_limits<double>::quiet_NaN();
    assert(model.observe(input).collector==Collector::Unknown);
    input.rearmV=5.;input.railV=0.;
    assert(model.observe(input).collector==Collector::Unknown);
    input.railV=5.;
    assert(IgnitionFeedbackS510(Board::M173_660).observe(input).collector==Collector::Unknown);
    assert(IgnitionFeedbackS510(Board::Late277).observe(input).collector==Collector::Unknown);
    std::cout<<"PASS S510 ideal DC topology: four coil channels, hysteresis, active-low collector, explicit rearm, missing observations, board qualification; CPU_NOT_ATTACHED\n";
}
