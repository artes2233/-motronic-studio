#pragma once
#include <optional>
namespace motronic::m43::selector {
// BMW E36 ECE 1998 ETM 1210.19-04: X6000/65 is selector L2.
// Connector semantics only; there is no established internal ASIC pin/register.
enum class Position { P, R, N, D, Three, Two, One };
inline std::optional<bool> pnAtConnector(std::optional<Position> p, bool kl15) {
    if (!kl15 || !p) return std::nullopt;
    return *p==Position::P || *p==Position::N;
}
// The engine intervention line at X6000/64 does not yet have a qualified signal
// polarity/encoding. Do not convert a modeled torque request into a wire level.
inline std::optional<bool> interventionAtConnector(){return std::nullopt;}
}
