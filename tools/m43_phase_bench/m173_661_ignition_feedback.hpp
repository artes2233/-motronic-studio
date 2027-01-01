// Independent ideal DC circuit from measured/reconstructed Bosch 661 board schematic.
// B57678 is described as a probable LM2903. This is an explicit conditional comparator
// model, not a measurement of the chip or hardware-derived CPU feedback.
#pragma once
#include "m43_board_periphery.hpp"
#include <array>
#include <cmath>
#include <optional>
namespace motronic::m43::board661 {
struct IgnFeedbackPins {
    static constexpr unsigned cpuFaultPin=6;  // P4.4
    static constexpr unsigned cpuRearmPin=23; // P3.2 / INT0
    static constexpr std::array<unsigned,4> coilConnectorPins{{25,52,24,51}};
};
enum class Collector { Unknown, SinkingLow, Released };
struct S510Inputs {
    std::optional<double> railV, runInputV, rearmV;
    std::array<std::optional<double>,4> primaryV{}; // cylinder 1..4 connector voltage, not a coil command
};
struct S510Nodes {
    double referenceV=0, primarySenseV=0, outputV=0;
    bool rearmSink=false;
};
struct S510Sample {
    Collector collector=Collector::Unknown;
    std::optional<S510Nodes> nodes{};
};
class IgnitionFeedbackS510 {
    Board board_;
    Collector previous_=Collector::Unknown;
    static bool nonnegative(const std::optional<double>& v){return v&&std::isfinite(*v)&&*v>=0;}
    static bool valid(const S510Inputs& i){
        if(!nonnegative(i.railV)||!nonnegative(i.runInputV)||!nonnegative(i.rearmV)||
           *i.railV<=0||*i.rearmV>*i.railV)return false;
        for(const auto& v:i.primaryV)if(!nonnegative(v))return false;
        return true;
    }
    static std::optional<S510Nodes> stable(const S510Inputs& i,Collector assumption) {
        constexpr double rRun=90900, rRefTop=6800,rRefBottom=3010,rFeedback=3480, rOutput=2610;
        constexpr double rSenseTop=3650,rSenseBottom=1400,rPrimary=105000+90900;
        const double v=*i.railV;
        // Open output: R2028 and R2031 form one series path from 5V.
        // Sinking output: ideal zero at A, R2031 is a reference pulldown.
        const bool low=assumption==Collector::SinkingLow;
        const double branch=low?rFeedback:rFeedback+rOutput;
        const double ref=(v/rRefTop+*i.runInputV/rRun+(low?0.0:v/branch))/
                         (1/rRefTop+1/rRun+1/rRefBottom+1/branch);
        // Conservative common-mode guard for the depicted LM2903 circuit;
        // neither actual offset nor voltage/current saturation was measured.
        if(ref<0||ref>v-2||!std::isfinite(ref)||std::abs(ref-*i.rearmV)<1e-9)return {};
        const bool bSink=*i.rearmV>ref;
        double numerator=v/rSenseTop;
        for(const auto& p:i.primaryV)numerator+=*p/rPrimary;
        const double sense=bSink?0.0:numerator/(1/rSenseTop+1/rSenseBottom+4/rPrimary);
        // One comparator input (ref) is in valid common mode. Stay within
        // the supplied board rail for the other; no clipped/synthetic data.
        if(!std::isfinite(sense)||sense<0||sense>v||std::abs(sense-ref)<1e-9)return {};
        if((sense>ref)!=low)return {}; // this assumed collector state isn't a stable DC solution
        const double out=low?0.0:(v/rOutput+ref/rFeedback)/(1/rOutput+1/rFeedback);
        return S510Nodes{ref,sense,out,bSink};
    }
public:
    explicit IgnitionFeedbackS510(Board b):board_(b){}
    void invalidate(){previous_=Collector::Unknown;} // power loss or absent observation
    S510Sample observe(const S510Inputs& i) {
        if(board_!=Board::M173_661||!valid(i)){invalidate();return {};}
        const auto low=stable(i,Collector::SinkingLow), high=stable(i,Collector::Released);
        // Bistable region preserves a known preceding state. A missing observation
        // invalidates history; if neither or both states are possible, fail closed.
        if(previous_==Collector::SinkingLow&&low)return {previous_,low};
        if(previous_==Collector::Released&&high)return {previous_,high};
        if(bool(low)==bool(high)){invalidate();return {};}
        previous_=low?Collector::SinkingLow:Collector::Released;
        return {previous_,low?low:high};
    }
};
}
