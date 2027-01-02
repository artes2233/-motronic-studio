// Conditional ordinary ignition-drive logic for the reconstructed Bosch 661 board.
// The source is the schematic author’s own S500 logic bench test, 09 Mar 2018,
// and his S600 timing-chain report (see docs/blocks/M43_S500_S600_LOGIC_RU.md).
// This is a model of the driver gate, not an S702 register emulator. No coil
// current, spark, start permission or S510 response is derived.
#pragma once
#include "m43_board_periphery.hpp"
#include <array>
#include <optional>

namespace motronic::m43::board661 {
class IgnitionDriveS600S500 {
public:
    using Level = std::optional<bool>;
    enum class Drive { Unknown, Inactive, Active };
    enum class BaseCurrent { Unknown, Disabled, Enabled };
    static constexpr unsigned dwellCpuPin=31, tsPin=18, zdgPin=16, nrsPin=1, enablePin=11;
    static constexpr std::array<unsigned,4> inputPins{{19,18,17,16}};
    static constexpr std::array<unsigned,4> coilConnectorPins{{25,52,24,51}};
    struct Inputs {
        // Board is powered and normal signal path is known. A power fault
        // or T730 conducting may alter the circuit; its output is not guessed.
        Level powered{}, t730Clear{}, p15{};
        // Independent S500 inputs. Their origin must remain the S702 outputs,
        // not the P1.5 timing line and not a guessed cylinder sequence.
        Level en11{};
        std::array<Level,4> selectHigh{};
        // NRS voltage polarity is not qualified by the evidence in this
        // module. Only an independently established semantic state can be used.
        BaseCurrent nrs=BaseCurrent::Unknown;
    };
    struct Result {
        Level ts{}, zdg{}, nrsLevel{};
        std::array<Drive,4> baseCommand{{Drive::Unknown,Drive::Unknown,Drive::Unknown,Drive::Unknown}};
    };
    explicit IgnitionDriveS600S500(Board board) : board_(board) {}
    Result evaluate(const Inputs& s) const {
        Result r;
        if (board_!=Board::M173_661 || s.powered!=true) return r;
        if (s.t730Clear==true && s.p15.has_value()) {
            r.ts=*s.p15;
            r.zdg=!*s.p15;
            r.nrsLevel=r.zdg; // same physical net from S600.16 to S500.1
        }
        for (unsigned i=0;i<4;++i) {
            const auto selected=s.selectHigh[i];
            if (s.en11==false || selected==true || s.nrs==BaseCurrent::Disabled)
                r.baseCommand[i]=Drive::Inactive;
            else if (s.en11==true && selected==false && s.nrs==BaseCurrent::Enabled)
                r.baseCommand[i]=Drive::Active;
        }
        return r;
    }
private:
    Board board_;
};
}
