#pragma once
// Engine-side model only. No DME registers, serial output or start-authorization logic.
#include <array>
#include <cmath>
#include <cstdint>
#include <limits>
#include <optional>
#include <stdexcept>

namespace motronic::m43 {
using TimeUs = std::uint64_t;
inline constexpr std::array<int,4> firing_order{1,3,4,2};

inline unsigned index(int cylinder) {
    if (cylinder < 1 || cylinder > 4) throw std::out_of_range("cylinder");
    return static_cast<unsigned>(cylinder-1);
}
inline double wrap720(double v) {
    const double r = std::fmod(v,720.0);
    return r < 0.0 ? r + 720.0 : r;
}
inline double compressionTdc(int cylinder) {
    index(cylinder);
    for (unsigned i=0;i<firing_order.size();++i)
        if (firing_order[i]==cylinder) return 180.0*i;
    throw std::logic_error("firing order");
}

// Logical 720 degree engine position, not an OEM electrical cam waveform.
class Phase {
    double absolute_deg_{};
public:
    explicit Phase(double initial=0.0) : absolute_deg_(initial) {
        if (!std::isfinite(initial) || initial < 0) throw std::invalid_argument("phase");
    }
    double advance(TimeUs dt, double rpm) {
        if (!std::isfinite(rpm) || rpm < 0) throw std::invalid_argument("rpm");
        double next=absolute_deg_+static_cast<double>(dt)*rpm*6e-6;
        if (!std::isfinite(next)) throw std::overflow_error("phase");
        absolute_deg_=next;
        return cycle();
    }
    double cycle() const {return wrap720(absolute_deg_);}
    double cam_degrees() const {return cycle()/2.0;}
    double cylinder_phase(int c) const {return wrap720(cycle()-compressionTdc(c));}
};

struct Channel {
    TimeUs injector_us{};
    TimeUs effective_us{};
    unsigned injections{};
    TimeUs coil_us{};
    unsigned sparks{};
    bool injector_open{};
    bool coil_charged{};
};
struct Sample {
    TimeUs begin_us{}, end_us{};
    std::array<Channel,4> cylinder{};
};

// Consume independent observed logical edges, never invent a pulse or spark.
// Snapshot is non-destructive; close_window() advances reporting interval without
// clearing a pulse which is still active. Completed pulses belong to the interval
// containing their close edge, including a start before the interval.
class ObservedOutputs {
    struct Edge {std::optional<TimeUs> inj,coil; TimeUs dead{};};
    std::array<Edge,4> edges_{};
    std::array<Channel,4> channels_{};
    TimeUs begin_,last_;
    void validate_time(TimeUs t) const {
        if (t < last_) throw std::invalid_argument("non-monotonic time");
    }
public:
    explicit ObservedOutputs(TimeUs start=0):begin_(start),last_(start){}
    void injector(int c, bool active, TimeUs t, TimeUs dead_us=0) {
        auto i=index(c); validate_time(t); auto& e=edges_[i]; auto& a=channels_[i];
        if(active) {
            if(e.inj) throw std::logic_error("duplicate injector opening");
            e.inj=t; e.dead=dead_us;
        } else {
            if(!e.inj || *e.inj==t) throw std::logic_error("invalid injector close");
            TimeUs duration=t-*e.inj;
            a.injector_us+=duration;
            a.effective_us+=duration>e.dead?duration-e.dead:0;
            ++a.injections; e.inj.reset();
        }
        last_=t;
    }
    void coil(int c, bool charging, TimeUs t) {
        auto i=index(c); validate_time(t); auto& e=edges_[i]; auto& a=channels_[i];
        if(charging) {
            if(e.coil) throw std::logic_error("duplicate coil charging");
            e.coil=t;
        } else {
            if(!e.coil || *e.coil==t) throw std::logic_error("invalid coil release");
            a.coil_us+=t-*e.coil;
            ++a.sparks; e.coil.reset();
        }
        last_=t;
    }
    Sample snapshot(TimeUs t) const {
        validate_time(t);
        Sample s{begin_,t,channels_};
        for(unsigned i=0;i<4;++i){
            s.cylinder[i].injector_open=edges_[i].inj.has_value();
            s.cylinder[i].coil_charged=edges_[i].coil.has_value();
        }
        return s;
    }
    Sample close_window(TimeUs t) {
        auto s=snapshot(t);
        channels_={}; begin_=last_=t; return s;
    }
};
} // namespace motronic::m43
