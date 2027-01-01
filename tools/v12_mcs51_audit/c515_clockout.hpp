#pragma once
#include <cstdint>
#include <optional>

namespace motronic::v12::c515 {
// Siemens SAB 80C515/80C535 User's Manual, 08.95, §7.9, pp.110–111.
// Independent ideal digital component; no mapping to S702, EML or other board.
enum class Device { Unknown, Sab80C515, Sab80C535 };
enum class Mode { Unknown, Active, Idle, PowerDown, Reset };
enum class Route { Unqualified, AlternateFunctionDisabled, PortNotReleased, ClockOutput };
struct Sample {
    Route route;
    std::optional<bool> level;
};
class ClockOut {
    Device device_;
public:
    explicit constexpr ClockOut(Device d):device_(d){}
    // oscillatorPhase: 0=S1P1, ... 11=S6P2. The caller must establish
    // phase from its own qualified clock; subcycle edges are not inferred.
    constexpr Sample sample(uint8_t adcon, uint8_t port1Latch,
                            std::optional<unsigned> oscillatorPhase, Mode mode) const {
        if(device_==Device::Unknown||(mode!=Mode::Active&&mode!=Mode::Idle))
            return {Route::Unqualified,std::nullopt};
        if(!(adcon&0x40)) return {Route::AlternateFunctionDisabled,std::nullopt};
        if(!(port1Latch&0x40)) return {Route::PortNotReleased,std::nullopt};
        if(!oscillatorPhase || *oscillatorPhase>=12)
            return {Route::Unqualified,std::nullopt};
        return {Route::ClockOutput,*oscillatorPhase==4||*oscillatorPhase==5};
    }
    constexpr std::optional<double> frequency(std::optional<double> oscillatorHz) const {
        // The caller owns oscillator identification/measurement. Don't
        // supply a default frequency or claim an exact speed grade.
        if(device_==Device::Unknown||!oscillatorHz||!(*oscillatorHz>0)
            ||!(*oscillatorHz<=20'000'000.0)) return std::nullopt;
        return *oscillatorHz/12.0;
    }
};
}
