#pragma once
// Logical engine-side sensor waveform; electrical conditioning and exact cam
// angle remain board/profile-specific. No DME authorization or memory access.
#include <algorithm>
#include <cmath>
#include <cstdint>
#include <stdexcept>
#include <vector>
namespace motronic::m43 {
enum class Sensor { crank, cam };
struct SensorEdge {
    double us;
    Sensor sensor;
    bool high;
};
class SensorEdges {
    long double phase_ = 0;
    long double time_ = 0;
    long double cam_rise_, cam_fall_;
    bool crank_fault_ = false, cam_fault_ = false;
public:
    // Values in crank degrees over a full cycle. A measured angle is required
    // before use as an OEM-specific waveform.
    explicit SensorEdges(double cam_rise, double cam_width)
      : cam_rise_(cam_rise), cam_fall_(cam_rise + cam_width) {
        if (!std::isfinite(cam_rise) || !std::isfinite(cam_width) ||
            cam_rise < 0 || cam_rise >= 720 || cam_width <= 0 ||
            cam_rise + cam_width >= 720) throw std::invalid_argument("cam profile");
    }
    void faults(bool crank, bool cam) { crank_fault_ = crank; cam_fault_ = cam; }
    double phase() const {return static_cast<double>(std::fmod(phase_,720.L));}
    double time_us() const {return static_cast<double>(time_);}
    std::vector<SensorEdge> advance(std::uint64_t dt_us, double rpm) {
        if (!std::isfinite(rpm) || rpm < 0 || rpm > 10000 || dt_us > 10000000)
            throw std::invalid_argument("speed or timestep");
        std::vector<SensorEdge> out;
        const long double speed=static_cast<long double>(rpm)*6.L/1000000.L;
        const long double end=phase_+speed*dt_us;
        if(speed>0) {
            auto emit = [&](long double a,Sensor sensor,bool high) {
                if(a>phase_+1e-9L && a<=end+1e-9L)
                    out.push_back({static_cast<double>(time_+(a-phase_)/speed),sensor,high});
            };
            if(!crank_fault_) {
                auto first=static_cast<std::uint64_t>(std::floor(phase_/6.L));
                auto last=static_cast<std::uint64_t>(std::floor((end+1e-9L)/6.L));
                for(auto i=first;i<=last;++i) if(i%60<58) {
                    emit(i*6.L,Sensor::crank,true);
                    emit(i*6.L+3.L,Sensor::crank,false);
                }
            }
            if(!cam_fault_) {
                auto first=static_cast<std::uint64_t>(std::floor(phase_/720.L));
                auto last=static_cast<std::uint64_t>(std::floor((end+1e-9L)/720.L));
                for(auto i=first;i<=last;++i) {
                    emit(i*720.L+cam_rise_,Sensor::cam,true);
                    emit(i*720.L+cam_fall_,Sensor::cam,false);
                }
            }
            std::sort(out.begin(),out.end(),[](const auto& a,const auto& b) {
                return a.us!=b.us ? a.us<b.us : a.sensor<b.sensor;
            });
        }
        phase_=end; time_+=dt_us;
        return out;
    }
    // Independent engine-side linear RPM ramp. Integrate crank angle and
    // invert its monotonic progression for edge timestamps. No ECU inputs.
    std::vector<SensorEdge> advanceRamp(std::uint64_t dt_us,double start_rpm,double end_rpm) {
        if (!std::isfinite(start_rpm)||!std::isfinite(end_rpm)||start_rpm<0||end_rpm<0||
            start_rpm>10000||end_rpm>10000||dt_us>10000000||
            (dt_us==0&&start_rpm!=end_rpm))
            throw std::invalid_argument("speed or timestep");
        if(start_rpm==end_rpm)return advance(dt_us,start_rpm);
        std::vector<SensorEdge> out;
        const long double v0=static_cast<long double>(start_rpm)*6.L/1000000.L;
        const long double v1=static_cast<long double>(end_rpm)*6.L/1000000.L;
        const long double dt=dt_us;
        const long double travel=(v0+v1)*dt/2;
        const long double end=phase_+travel;
        if(travel>0) {
            const long double accel=(v1-v0)/dt;
            auto emit = [&](long double a,Sensor sensor,bool high) {
                if(a>phase_+1e-9L && a<=end+1e-9L) {
                    const long double distance=std::min(a-phase_,travel);
                    // Cancellation-free positive root, valid also when one
                    // endpoint is zero. Clamp rounding at an interval boundary.
                    const long double v=std::sqrt(std::max(0.L,v0*v0+2*accel*distance));
                    const long double elapsed=std::clamp(2*distance/(v0+v),0.L,dt);
                    out.push_back({static_cast<double>(time_+elapsed),sensor,high});
                }
            };
            if(!crank_fault_) {
                auto first=static_cast<std::uint64_t>(std::floor(phase_/6.L));
                auto last=static_cast<std::uint64_t>(std::floor((end+1e-9L)/6.L));
                for(auto i=first;i<=last;++i) if(i%60<58) {
                    emit(i*6.L,Sensor::crank,true);
                    emit(i*6.L+3.L,Sensor::crank,false);
                }
            }
            if(!cam_fault_) {
                auto first=static_cast<std::uint64_t>(std::floor(phase_/720.L));
                auto last=static_cast<std::uint64_t>(std::floor((end+1e-9L)/720.L));
                for(auto i=first;i<=last;++i) {
                    emit(i*720.L+cam_rise_,Sensor::cam,true);
                    emit(i*720.L+cam_fall_,Sensor::cam,false);
                }
            }
            std::sort(out.begin(),out.end(),[](const auto& a,const auto& b) {
                return a.us!=b.us ? a.us<b.us : a.sensor<b.sensor;
            });
        }
        phase_=end; time_+=dt_us;
        return out;
    }
};
}
