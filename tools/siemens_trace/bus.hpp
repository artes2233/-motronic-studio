// Cold-start experiments only. No serial device, no ROM writes or fabricated replies.
#pragma once
#include "sim/machine.hpp"
#include "../ms4x_peripheral/c167_intent.hpp"
#include <stdexcept>

namespace trace {
using namespace oc166::sim;
using Byte = std::uint8_t;
using Word = std::uint16_t;
using Bytes = std::vector<Byte>;
struct Halt { std::string reason; Addr address; };
struct Stats {
    unsigned reads=0, writes=0, unique=0;
    bool operator==(const Stats&) const = default;
};

// No direct_block: every CPU access must pass the initialized-byte check.
class Memory final : public Device {
    const std::string label;
    const Addr base;
    const unsigned span;
    std::vector<std::optional<Byte>> cells;
    const bool messages;
    unsigned index(Addr a) const {
        if (a < base || a-base >= span) throw Halt{label+"_RANGE",a};
        if (messages && ((a-base)<16 || (a&15)<7)) throw Halt{"CAN_REGISTER",a};
        return (a-base)%cells.size();
    }
public:
    Stats stats;
    Memory(std::string id, Addr start, unsigned size, unsigned aperture, bool dataOnly=false)
        : label(std::move(id)), base(start), span(aperture), cells(size), messages(dataOnly) {
        if (!size || size>span) throw std::invalid_argument("memory geometry");
    }
    std::string name() const override { return label; }
    Byte read8(Addr a) override {
        const auto& cell=cells[index(a)];
        if (!cell) throw Halt{label+"_UNWRITTEN",a};
        ++stats.reads;
        return *cell;
    }
    void write8(Addr a, Byte b) override {
        auto& cell=cells[index(a)];
        stats.unique+=!cell.has_value();
        ++stats.writes;
        cell=b;
    }
    void reset(bool power) override {
        if (power) { stats={}; std::fill(cells.begin(),cells.end(),std::nullopt); }
    }
};

class Flash final : public Device {
    const Bytes& image;
    const bool c166, alias, canWindow;
    Memory* mapping(Addr a, bool writing) {
        if (c166) {
            if (a>=0xd800 && a<0xf800) return &ram;
            if (a>=0xd000 && a<0xd800) {
                if (!canWindow || a<0xd080) throw Halt{writing?"CAN41_WRITE":"CAN41_READ",a};
                return &scratch;
            }
        } else if (!cpu || !(cpu->sfr_get(reg::BUSCON0)&0x400u)) throw Halt{"CS0_DISABLED",a};
        return nullptr;
    }
public:
    Machine* cpu=nullptr;
    unsigned reads=0, mirrored=0;
    Memory ram{"RAM41",0xd800,8192,8192}, scratch{"WINDOW41",0xd080,0x780,0x780};
    Flash(const Bytes& rom,bool is41,bool mirror,bool can)
        : image(rom),c166(is41),alias(mirror),canWindow(can) {}
    std::string name() const override { return "immutable_flash"; }
    Byte read8(Addr a) override {
        if (auto* m=mapping(a,false)) return m->read8(a);
        Addr off=c166?(a^0x4000):a;
        if (off>=image.size()) {
            if (!alias || c166 || off>=0x100000) throw Halt{"ROM_RANGE",a};
            off-=0x80000;
            ++mirrored;
        }
        ++reads;
        return image.at(off);
    }
    void write8(Addr a,Byte v) override {
        if (auto* m=mapping(a,true)) return m->write8(a,v);
        throw Halt{"ROM_WRITE",a};
    }
    void poke8(Addr a,Byte) override { throw Halt{"DEBUG_WRITE",a}; }
};

struct Transfer {
    Addr address;
    unsigned width;
    Word value;
    bool operator==(const Transfer&) const = default;
};

// Candidate with an unobserved write-only load. No assumption that CS3 is RAM.
class Capture final : public Device {
    Machine& cpu;
    const Addr expected;
    void record(Addr a,unsigned width,Word v) {
        auto w=ms4x::decode_window(cpu.sfr_get(reg::ADDRSEL1+4),cpu.sfr_get(reg::BUSCON1+4));
        if (!w || !w->contains(a) || !w->contains(a+width-1) || w->base!=expected ||
            w->mode!=ms4x::CsMode::Write || w->data_bits!=16 || w->multiplexed || w->ready ||
            !ms4x::cs_pin_enabled(3,cpu.sfr_get(reg::RP0H)).value_or(false))
            throw Halt{"CS3_CONFIG",a};
        events.push_back({a,width,v});
    }
public:
    std::vector<Transfer> events;
    Capture(Machine& m,Addr base):cpu(m),expected(base){}
    std::string name() const override { return "CS3_capture"; }
    Byte read8(Addr a) override { throw Halt{"CS3_READ",a}; }
    void write8(Addr a,Byte v) override { record(a,1,v); }
    void write16(Addr a,Word v) override { record(a,2,v); }
};
}
