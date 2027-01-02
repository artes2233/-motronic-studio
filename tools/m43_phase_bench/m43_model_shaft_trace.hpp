#pragma once
// Model-only adapter for a sequence of ordinary engine RPM samples. It is not
// an electrical waveform, observation of ECU input, or virtual ECU runtime.
#include "m43_sensor_edges.hpp"
#include <string>
#include <utility>
namespace motronic::m43 {
struct ModelRpmSample {
    std::string run;
    std::uint64_t sequence, time_us;
    double rpm;
};
struct ModelShaftWindow {
    const char* source = "MODEL_INTERPOLATED";
    std::string run;
    std::uint64_t from_sequence,to_sequence,from_us,to_us;
    double phase_deg;
    std::vector<SensorEdge> edges; // relative to first model sample, microseconds
};
class ModelShaftTrace {
    ModelRpmSample last_;
    SensorEdges edges_;
    static bool valid(const ModelRpmSample& s) {
        return !s.run.empty() && std::isfinite(s.rpm) && s.rpm>=0 && s.rpm<=10000;
    }
public:
    // The anchor is model-relative zero, not measured crank/cam phase.
    // cam offset/width are explicitly supplied logical parameters.
    ModelShaftTrace(ModelRpmSample anchor,double logical_cam_rise,double logical_cam_width)
      :last_(std::move(anchor)),edges_(logical_cam_rise,logical_cam_width) {
        if(!valid(last_))throw std::invalid_argument("model anchor");
    }
    ModelShaftWindow append(ModelRpmSample next) {
        // Do not bridge a missing window, replay, foreign run, or stale sample.
        if(!valid(next)||next.run!=last_.run||next.sequence<=last_.sequence||
            next.sequence-last_.sequence!=1||next.time_us<=last_.time_us||
            next.time_us-last_.time_us>250000)
            throw std::invalid_argument("model sample order, run or gap");
        auto e=edges_.advanceRamp(next.time_us-last_.time_us,last_.rpm,next.rpm);
        ModelShaftWindow w{"MODEL_INTERPOLATED",next.run,last_.sequence,next.sequence,
                           last_.time_us,next.time_us,edges_.phase(),std::move(e)};
        last_=std::move(next);
        return w;
    }
};
}
