#pragma once
#include "m43_sensor_edges.hpp"
#include "m43_phase.hpp"
#include <array>
#include <cmath>
#include <optional>
#include <stdexcept>
#include <vector>
#include <utility>
namespace motronic::m43 {
enum class Board { Late277, M173_660, M173_661 };
enum class Wire { Tps, Vaf, Iat, Ect, Lambda, Knock12, Knock34, Crank, Cam, CamGround, Battery, Ignition, RelaySupply, CoolantSwitch, AcRequest, AcPressure, Speed, Pump, MainRelay, Iac1, Iac2, Purge, O2Heater, Disa, Fan, AcCut, Injector1, Injector2, Injector3, Injector4, Coil1, Coil2, Coil3, Coil4 };
// BMW E36 ETM 1998, 1210.19 a-c: physical X6000 pin identity only.
// No claim of the internal S702 register, ADC number, wire polarity, or timing.
inline std::optional<unsigned> connectorPin(Board b,Wire w) {
    if(b==Board::Late277)return {};
    switch(w) {
    case Wire::Tps:return 12;case Wire::Vaf:return 41;
    case Wire::Iat:return 77;case Wire::Ect:return 78;case Wire::Lambda:return 70;
    case Wire::Knock12:return 42;case Wire::Knock34:return 15;
    case Wire::Crank:return 67;case Wire::Cam:return 16;case Wire::CamGround:return 44; // sensor return is not its signal
    case Wire::Battery:return 26;case Wire::Ignition:return 56;case Wire::RelaySupply:return 54;
    case Wire::CoolantSwitch:return 62;case Wire::AcRequest:return 83;case Wire::AcPressure:return 82;case Wire::Speed:return 73;
    case Wire::Pump:return 1;case Wire::MainRelay:return 27;case Wire::Iac1:return 2;case Wire::Iac2:return 29;
    case Wire::Purge:return 36;case Wire::O2Heater:return 37;case Wire::Disa:return 18;case Wire::Fan:return 46;case Wire::AcCut:return 48;
    case Wire::Injector1:return 32;case Wire::Injector2:return 3;case Wire::Injector3:return 31;case Wire::Injector4:return 4;
    case Wire::Coil1:return 25;case Wire::Coil2:return 52;case Wire::Coil3:return 24;case Wire::Coil4:return 51;
    }
    return {};
}
inline constexpr std::array<Wire,4> injectors{Wire::Injector1,Wire::Injector2,Wire::Injector3,Wire::Injector4};
inline constexpr std::array<Wire,4> coils{Wire::Coil1,Wire::Coil2,Wire::Coil3,Wire::Coil4};
enum class Units { Volts, Ohms, Logic };
struct PinValue { Wire signal; std::optional<unsigned> connector; Units unit; std::optional<double> value; };
struct PlantInputs {
    double batteryV=12.6;bool ignition=false,relayPowered=false;
    double tpsPct=0;double iatC=20,ectC=20;
    std::optional<double> vafV,lambdaV,knock12V,knock34V;
    bool tpsFault=false,iatFault=false,ectFault=false;
    bool acRequest=false,acPressure=false,coolantSwitch=false;
};
inline void validRange(double value,double min,double max) {
    if(!std::isfinite(value)||value<min||value>max)throw std::invalid_argument("sensor value out of range");
}
// Nominal NTC curve reused from the earlier m17 model; resistance at the
// harness, not a claimed exact later ADC transfer characteristic.
inline double ntcOhms(double t) {
    static constexpr double ts[]={-30,-20,-10,0,10,20,30,40,50,60,70,80,90,100,110,120,130};
    static constexpr double rs[]={26114,15462,9397,5896,3792,2500,1707,1175,834,596,436,323,243,187,144,113,89};
    validRange(t,-30,130);
    for(unsigned i=1;i<17;++i)if(t<=ts[i])return rs[i-1]*std::pow(rs[i]/rs[i-1],(t-ts[i-1])/(ts[i]-ts[i-1]));
    throw std::logic_error("NTC");
}
struct ConnectorEdge { double us; Wire signal; std::optional<unsigned> connector; bool high; };
class PlantHarness {
    Board board_;
    SensorEdges edges_;
public:
    PlantHarness(Board b,double phase,double width):board_(b),edges_(phase,width){}
    std::vector<PinValue> sample(const PlantInputs& s)const {
        validRange(s.batteryV,0,18);validRange(s.tpsPct,0,100);
        for(auto x:{s.vafV,s.lambdaV,s.knock12V,s.knock34V})if(x)validRange(*x,0,5);
        validRange(s.ectC,-30,130);validRange(s.iatC,-30,130);
        std::vector<PinValue> out;
        auto push=[&](Wire w,Units unit,std::optional<double> v){out.push_back({w,connectorPin(board_,w),unit,v});};
        push(Wire::Battery,Units::Volts,s.batteryV);
        push(Wire::Ignition,Units::Logic,s.ignition?1:0);
        push(Wire::RelaySupply,Units::Volts,s.relayPowered?s.batteryV:0);
        push(Wire::Tps,Units::Volts,s.tpsFault||!s.relayPowered?std::nullopt:std::optional<double>{0.5+0.04*s.tpsPct});
        push(Wire::Vaf,Units::Volts,s.vafV);push(Wire::Lambda,Units::Volts,s.lambdaV);
        push(Wire::Iat,Units::Ohms,s.iatFault?std::nullopt:std::optional<double>{ntcOhms(s.iatC)});
        push(Wire::Ect,Units::Ohms,s.ectFault?std::nullopt:std::optional<double>{ntcOhms(s.ectC)});
        push(Wire::Knock12,Units::Volts,s.knock12V);push(Wire::Knock34,Units::Volts,s.knock34V);
        push(Wire::AcRequest,Units::Logic,s.acRequest?1:0);push(Wire::AcPressure,Units::Logic,s.acPressure?1:0);
        push(Wire::CoolantSwitch,Units::Logic,s.coolantSwitch?1:0);
        return out;
    }
    void sensorFaults(bool ckp,bool cmp){edges_.faults(ckp,cmp);}
    std::vector<ConnectorEdge> step(TimeUs dt,double rpm) {
        std::vector<ConnectorEdge> result;
        for(auto e:edges_.advance(dt,rpm)){auto w=e.sensor==Sensor::crank?Wire::Crank:Wire::Cam;result.push_back({e.us,w,connectorPin(board_,w),e.high});}
        return result;
    }
};
// Consume edges only from an already observed connector source. No ECU command
// is derived from this model. Logic levels are normalized by caller, not
// inferred from a particular driver IC/schematic.
class ConnectorOutputs {
    Board board_;ObservedOutputs cylinders_;
    std::array<std::optional<bool>,2> idle_{};
    static constexpr std::array<Wire,7> auxiliaries{Wire::Pump,Wire::MainRelay,Wire::Purge,Wire::O2Heater,Wire::Disa,Wire::Fan,Wire::AcCut};
    std::array<std::optional<bool>,7> auxiliary_{};
    TimeUs last_=0;
public:
    explicit ConnectorOutputs(Board b):board_(b){}
    bool observe(unsigned pin,bool active,TimeUs t,TimeUs dead=0){
        if(t<last_)throw std::invalid_argument("late output event");
        for(unsigned i=0;i<4;++i){
            if(connectorPin(board_,injectors[i])==pin){cylinders_.injector(i+1,active,t,dead);last_=t;return true;}
            if(connectorPin(board_,coils[i])==pin){cylinders_.coil(i+1,active,t);last_=t;return true;}
        }
        for(unsigned i=0;i<2;++i)if(connectorPin(board_,i?Wire::Iac2:Wire::Iac1)==pin){idle_[i]=active;last_=t;return true;}
        for(unsigned i=0;i<auxiliaries.size();++i)if(connectorPin(board_,auxiliaries[i])==pin){auxiliary_[i]=active;last_=t;return true;}
        return false;
    }
    Sample snapshot(TimeUs t)const{if(t<last_)throw std::invalid_argument("late snapshot");return cylinders_.snapshot(t);}
    std::array<std::optional<bool>,2> idle()const{return idle_;}
    std::optional<bool> auxiliary(Wire w)const{for(unsigned i=0;i<auxiliaries.size();++i)if(auxiliaries[i]==w)return auxiliary_[i];return {};}
};
}
