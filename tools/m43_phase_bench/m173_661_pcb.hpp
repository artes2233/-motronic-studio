#pragma once
#include "m43_board_periphery.hpp"
#include "adc515_ideal.hpp"
#include <array>
#include <optional>
#include <cstdint>
#include <cmath>
namespace motronic::m43::board661 {
// PCB schematic M1p7p3_Sch.pdf (9ebfe81c...), S700/S900/S550.
// Board correspondence is documented for 0261203661 as a research sample;
// this is not a measured production ECU, nor applied to 277 or 660.
struct AdcPin { unsigned channel,packagePin; std::optional<unsigned> connectorPin; std::optional<Wire> signal; };
inline constexpr std::array<AdcPin,8> adcPins{{
    {0,20,41,Wire::Vaf},{1,19,26,Wire::Battery},
    {2,18,77,Wire::Iat},{3,17,78,Wire::Ect},
    {4,16,12,Wire::Tps},{5,15,70,Wire::Lambda},
    {6,14,std::nullopt,std::nullopt},{7,13,std::nullopt,std::nullopt} // unknown knock-processor outputs, not raw bank inputs
}};
struct ShaftPin { Wire signal;unsigned connectorPin,packagePin; const char* cpuPort; };
inline constexpr std::array<ShaftPin,2> shaftPins{{
    {Wire::Crank,67,36,"P1.0/INT3/CC0"},{Wire::Cam,16,25,"P3.4/T0"}
}};
struct InjectorGroup { unsigned packagePin; std::array<unsigned,2> cylinders,connectorPins; };
inline constexpr std::array<InjectorGroup,2> injectionGroups{{
    {34,{2,4},{3,4}}, {33,{1,3},{32,31}}
}};
// A logic command route, not an observed injector edge or driver enable.
// No callback to ConnectorOutputs or engine model.
inline std::optional<InjectorGroup> commandRoute(Board board,unsigned packagePin) {
    if(board!=Board::M173_661)return {};
    for(auto g:injectionGroups)if(g.packagePin==packagePin)return g;
    return {};
}
// DC circuit model: R2007=56.2k, R2008=14.7k; IAT/CLT each 1k pullup to 5V,
// series 68.1 ohm into high-impedance ADC, not dynamic RC/diode/load model.
// VAM/TPS inputs are ideal stiff connector-voltage stimuli. Actual sensor
// curve/source impedance and mid-current driver feedback remain unqualified.
inline double batteryDivider(double v){validRange(v,0,18);return v*14700.0/(56200.0+14700.0);}
inline double thermistorDivider(double ohms){if(!std::isfinite(ohms)||ohms<0)throw std::invalid_argument("NTC resistance");return 5.0*ohms/(1000.0+ohms);}
class AnalogModel {
    Board board_;PlantInputs inputs_;bool nominalReferenceAvailable_;
public:
    AnalogModel(Board board,PlantInputs inputs,bool nominalReferenceAvailable):
        board_(board),inputs_(inputs),nominalReferenceAvailable_(nominalReferenceAvailable){}
    std::optional<double> voltage(unsigned channel) const {
        if(channel>=8)throw std::out_of_range("AN0..7");
        if(board_!=Board::M173_661||!nominalReferenceAvailable_||!inputs_.relayPowered)return {};
        switch(channel) {
        case 0:if(inputs_.vafV){validRange(*inputs_.vafV,0,5);return inputs_.vafV;}return {};
        case 1:return batteryDivider(inputs_.batteryV);
        case 2:return inputs_.iatFault?std::nullopt:std::optional<double>{thermistorDivider(ntcOhms(inputs_.iatC))};
        case 3:return inputs_.ectFault?std::nullopt:std::optional<double>{thermistorDivider(ntcOhms(inputs_.ectC))};
        case 4:if(inputs_.tpsFault)return {};validRange(inputs_.tpsPct,0,100);return 0.5+0.04*inputs_.tpsPct;
        default:return {}; // S550 O2 and S252 knock transfer not yet qualified
        }
    }
    std::optional<std::uint8_t> raw(unsigned channel,std::uint8_t dapr)const {
        auto v=voltage(channel);if(!v)return {};
        try{return adc515Ideal(*v,dapr);}catch(const std::invalid_argument&){return {};}
    }
};
// Known high address connections, physical pin numbers distinct from bus bits.
// Requested CPU address levels, not observed output or register decode.
struct SignalLevel { unsigned physicalPin; bool level; };
inline std::array<SignalLevel,3> ppiHighAddress(std::uint16_t a){
    return {{{63,bool(a&0x2000)},{64,bool(a&0x4000)},{65,bool(a&0x8000)}}};
}
// S702 B30074 older M42 trace: S2Forum #1/#10, measured 13 ordinary
// initialization writes. 661 has a different B58011 device but matching
// external S702.66 -> S550.9 -> S550.10 -> SRAM CE1 net. This explicit
// candidate only accepts the exact observed old sequence; all others stop.
// No other register effect, timing, output driver, readback or security state.
struct InitPair { std::uint16_t addr;std::uint8_t data; };
inline constexpr std::array<InitPair,13> measuredEarlyInit{{
    {0xA081,0x01},{0xA010,0x81},{0xA011,0x81},{0xA040,0xff},{0xA041,0xff},
    {0xA002,0},{0xA003,0},{0xA004,0},{0xA005,0},{0xA008,0},{0xA009,0},
    {0xA021,0xd7},{0xA020,0xff}
}};
class StartupLatchCandidate {
    std::size_t count_=0; bool blocked_=false;
public:
    bool accept(std::uint16_t a,std::uint8_t v) {
        if(blocked_)return false;
        if(count_>=measuredEarlyInit.size() || measuredEarlyInit[count_].addr!=a || measuredEarlyInit[count_].data!=v){blocked_=true;return false;}
        ++count_;return true;
    }
    std::size_t matched()const{return count_;}
    bool candidateReady()const{return !blocked_&&count_==measuredEarlyInit.size();}
    // Early board measurement only supported A15 drives CE1 after init.
    // Restrict original low aperture already used in the emulator; do not
    // infer the complete 6264 address decoder or early board's other ports.
    bool candidateLowApertureSelected(std::uint16_t a)const{return candidateReady()&&a<0x400;}
    void reset(){count_=0;blocked_=false;}
};
}
