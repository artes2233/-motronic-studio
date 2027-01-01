// Ideal static analog switching only, independent of CPU bus.
#pragma once
#include <array>
#include <cmath>
#include <optional>
#include <stdexcept>
namespace ms4x {
enum class Role { Unknown, IntakeAir, Oil, Coolant };
constexpr std::array<int,8> package_pin{13,14,15,12,1,5,2,4};
constexpr std::array<Role,8> documented_roles{Role::Unknown,Role::IntakeAir,Role::Oil,Role::Coolant,Role::Unknown,Role::Unknown,Role::Unknown,Role::Unknown};
enum class State { Disconnected, UnknownInput, Connected };
struct Output { State state; std::optional<unsigned> channel; std::optional<double> voltage; };
inline Output sample(bool inhibit, bool c, bool b, bool a, const std::array<std::optional<double>,8>& inputs, double vcc){
    if(!std::isfinite(vcc) || vcc<=0) throw std::invalid_argument("supply");
    if(inhibit)return {State::Disconnected,std::nullopt,std::nullopt};
    unsigned channel=4u*c+2u*b+a;
    auto voltage=inputs[channel];
    if(!voltage || !std::isfinite(*voltage) || *voltage<0 || *voltage>vcc)return {State::UnknownInput,channel,std::nullopt};
    return {State::Connected,channel,voltage};
}
}
