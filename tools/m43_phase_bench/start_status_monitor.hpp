#pragma once
// A display/diagnostic boundary ONLY. This never writes to a DME, never
// constructs an authorization reply, and cannot authorize an engine start.
#include <chrono>
#include <cstdint>
#include <optional>
#include <string>
#include <utility>
namespace motronic::m43 {
using MonoTime = std::chrono::steady_clock::time_point;
enum class ReportedState { Unknown, Denied, Allowed };
enum class ReadOrigin { Unqualified, QualifiedLiveDiagnostic, Replay, Model };
enum class DisplayState { Unavailable, ReportedDenied, ReportedAllowed };
struct StartStatusObservation {
    std::string session;
    std::uint64_t sequence = 0;
    MonoTime received{};
    ReadOrigin origin = ReadOrigin::Unqualified;
    ReportedState state = ReportedState::Unknown;
    bool complete_reply = false;
};
// Implemented by a separately qualified, owner-bound, READ-ONLY diagnostic
// provider. Return the latest already received snapshot (nonblocking); the\n// caller's now is the display sample time, not the start of a bus transaction.\n// No serial challenge, credentials, key data or write operations.
class IStartStatusReader {
public:
    virtual ~IStartStatusReader() = default;
    virtual std::optional<StartStatusObservation> read_status() = 0;
};
class StartStatusMonitor {
    IStartStatusReader* const reader_;
    std::string session_;
    MonoTime opened_{};
    MonoTime last_time_{};
    std::uint64_t last_sequence_ = 0;
public:
    explicit StartStatusMonitor(IStartStatusReader* reader = nullptr)
        : reader_(reader) {}
    void open_session(std::string id, MonoTime opened) {
        session_=std::move(id); opened_=opened; last_time_=opened; last_sequence_=0;
    }
    void close() {session_.clear(); last_sequence_=0;}
    DisplayState poll(MonoTime now, std::chrono::milliseconds max_age) {
        if (!reader_ || session_.empty() || max_age.count()<=0 || now<opened_)
            return DisplayState::Unavailable;
        std::optional<StartStatusObservation> o;
        try { o=reader_->read_status(); } catch (...) { return DisplayState::Unavailable; }
        // Use host receipt time. Invalid/stale returns never reuse last success.
        if(!o || o->session!=session_ || o->origin!=ReadOrigin::QualifiedLiveDiagnostic ||
           !o->complete_reply || o->sequence<=last_sequence_ ||
           o->received<opened_ || o->received<last_time_ || o->received>now ||
           now-o->received>max_age)
            return DisplayState::Unavailable;
        last_sequence_=o->sequence;last_time_=o->received;
        switch(o->state) {
        case ReportedState::Denied: return DisplayState::ReportedDenied;
        case ReportedState::Allowed: return DisplayState::ReportedAllowed;
        default: return DisplayState::Unavailable;
        }
    }
};
}
