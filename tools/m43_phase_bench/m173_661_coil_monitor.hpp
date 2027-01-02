#pragma once
#include "m43_board_periphery.hpp"
#include <array>
#include <optional>

namespace motronic::m43::board661 {
// S500 logic-level observer for one continuous, time-ordered capture.
// Requires the actual enable + four individual command levels, never P1.5.
// This is not an ignition power stage or a spark detector.
class CoilMonitor {
public:
    using Level=std::optional<bool>;
    struct Frame {
        TimeUs us;
        Level enable;
        std::array<Level,4> inHigh; // S500 inputs 1..4, pins 19,18,17,16
    };
    struct Result {
        unsigned completed=0;
        TimeUs totalUs=0;
        std::optional<TimeUs> firstOn,firstOff;
        bool incomplete=false, unobserved=true;
    };
private:
    struct Channel {
        Result r;
        Level previousActive;
        std::optional<TimeUs> start;
        void sample(TimeUs t,Level enable,Level high) {
            // S500 is active only if enabled with the channel selected LOW.
            // Either a gate or a selector transition can end the interval.
            // Missing levels are gaps. Do not join across them.
            if(!enable.has_value() || !high.has_value()){
                r.incomplete=true;
                previousActive.reset();
                start.reset();
                return;
            }
            r.unobserved=false;
            const bool active=*enable && !*high;
            if(!previousActive.has_value()){
                if(active)r.incomplete=true; // no observed onset
            }else if(!*previousActive && active){
                start=t;
            }else if(*previousActive && !active && start.has_value()){
                if(!r.completed){r.firstOn=start;r.firstOff=t;}
                ++r.completed;
                r.totalUs+=t-*start;
                start.reset();
            }
            previousActive=active;
        }
    };
    std::optional<TimeUs> last_;
    std::array<Channel,4> ch_{};
public:
    explicit CoilMonitor(Board b) {
        if(b!=Board::M173_661)throw std::invalid_argument("661 only");
    }
    void observe(const Frame& f){
        if(last_ && f.us<=*last_)throw std::invalid_argument("require ordered frames");
        for(unsigned i=0;i<4;++i)ch_[i].sample(f.us,f.enable,f.inHigh[i]);
        last_=f.us;
    }
    Result result(unsigned cylinder) const {
        const auto& c=ch_.at(index(cylinder));
        auto r=c.r;
        if(c.start)r.incomplete=true;
        return r;
    }
};
}
