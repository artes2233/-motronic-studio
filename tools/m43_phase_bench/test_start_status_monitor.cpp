#include "start_status_monitor.hpp"
#include <cassert>
#include <iostream>
#include <stdexcept>
using namespace motronic::m43;
using namespace std::chrono_literals;
// Test-only reader, never compiled into a bench or registered as a provider.
struct Fixture final : IStartStatusReader {
    std::optional<StartStatusObservation> next;bool fail=false;
    std::optional<StartStatusObservation> read_status() override {
        if(fail)throw std::runtime_error("unavailable");return next;
    }
};
int main(){
    const MonoTime t=MonoTime{}+10s;
    StartStatusMonitor absent;absent.open_session("runA",t);
    assert(absent.poll(t+1s,500ms)==DisplayState::Unavailable);
    Fixture f;StartStatusMonitor m(&f);m.open_session("runA",t);
    assert(m.poll(t+1s,500ms)==DisplayState::Unavailable);
    f.next=StartStatusObservation{"runA",1,t+900ms,ReadOrigin::Replay,ReportedState::Allowed,true};
    assert(m.poll(t+1s,500ms)==DisplayState::Unavailable);
    f.next->origin=ReadOrigin::Model;
    assert(m.poll(t+1s,500ms)==DisplayState::Unavailable);
    f.next->origin=ReadOrigin::QualifiedLiveDiagnostic;
    f.next->session="runB";
    assert(m.poll(t+1s,500ms)==DisplayState::Unavailable);
    f.next->session="runA";f.next->received=t+2s;
    assert(m.poll(t+1s,500ms)==DisplayState::Unavailable);
    f.next->received=t+1ms;
    assert(m.poll(t+1s,500ms)==DisplayState::Unavailable);
    f.next->received=t+900ms;f.next->complete_reply=false;
    assert(m.poll(t+1s,500ms)==DisplayState::Unavailable);
    f.next->complete_reply=true;f.next->state=ReportedState::Denied;
    assert(m.poll(t+1s,500ms)==DisplayState::ReportedDenied);
    assert(m.poll(t+1s,500ms)==DisplayState::Unavailable); // no replay
    f.next->sequence=2;f.next->received=t+1100ms;f.next->state=ReportedState::Allowed;
    assert(m.poll(t+1200ms,500ms)==DisplayState::ReportedAllowed);
    f.fail=true;
    assert(m.poll(t+1300ms,500ms)==DisplayState::Unavailable);
    f.fail=false;m.close();
    assert(m.poll(t+1300ms,500ms)==DisplayState::Unavailable);
    m.open_session("runC",t+1500ms);
    assert(m.poll(t+1600ms,500ms)==DisplayState::Unavailable);
    std::cout<<"PASS: read-only STATUS monitor, unavailable without provider; rejects model/replay/foreign run/stale/duplicate/incomplete; displays observed status only. Actual EWS NOT_RUN.\n";
}
