#include "oem_start_observer.hpp"
#include <cassert>
#include <iostream>
using namespace motronic::m43;
using namespace std::chrono_literals;
struct ChainFixture final:IOemChainReader {std::optional<OemChainEvidence> next;std::optional<OemChainEvidence> read_chain()override{return next;}};
struct DmeFixture final:IStartStatusReader {std::optional<StartStatusObservation> next;std::optional<StartStatusObservation> read_status()override{return next;}};
int main(){
const MonoTime t=MonoTime{}+10s;
OemStartObserver no;no.open("exact",t);
auto a=no.poll(t+1s,500ms,Boundary::ExternalPeripheral,true);
assert(a.dme_status==DisplayState::Unavailable&&a.inventory.matched==Evidence::Unknown&&a.rom_artifact_present&&a.boundary==Boundary::ExternalPeripheral);
ChainFixture c; DmeFixture d;OemStartObserver monitor(&d,&c);monitor.open("one",t);
OemChainEvidence e;e.session="one";e.sequence=1;e.received=t+900ms;e.complete=true;e.origin=ReadOrigin::QualifiedLiveDiagnostic;e.variant=Variant::II;e.dme=e.ews=e.key=e.ring=e.transceiver=e.matched=e.source=Evidence::Present;c.next=e;
a=monitor.poll(t+1s,500ms,Boundary::ExternalPeripheral,true);
assert(a.inventory.matched==Evidence::Present&&a.dme_status==DisplayState::Unavailable);
c.next->sequence=2;c.next->session="other";
d.next=StartStatusObservation{"one",1,t+900ms,ReadOrigin::QualifiedLiveDiagnostic,ReportedState::Denied,true};
a=monitor.poll(t+1s,500ms,Boundary::Unknown,true);
assert(a.inventory.matched==Evidence::Unknown&&a.dme_status==DisplayState::ReportedDenied);
c.next->session="one";c.next->origin=ReadOrigin::Model;
d.next->sequence=2;d.next->origin=ReadOrigin::Model;d.next->state=ReportedState::Allowed;
a=monitor.poll(t+1s,500ms,Boundary::Unknown,true);
assert(a.inventory.matched==Evidence::Unknown&&a.dme_status==DisplayState::Unavailable);
c.next->origin=ReadOrigin::QualifiedLiveDiagnostic;c.next->received=t+1ms;
assert(monitor.poll(t+1s,500ms,Boundary::Unknown,true).inventory.matched==Evidence::Unknown);
c.next->received=t+900ms;c.next->complete=false;
assert(monitor.poll(t+1s,500ms,Boundary::Unknown,true).inventory.matched==Evidence::Unknown);
c.next->complete=true;c.next->matched=Evidence::Absent;
a=monitor.poll(t+1s,500ms,Boundary::Unknown,true);
assert(a.inventory.matched==Evidence::Absent&&a.dme_status==DisplayState::Unavailable);
assert(monitor.poll(t+1s,500ms,Boundary::Unknown,true).inventory.matched==Evidence::Unknown);
monitor.close();
assert(monitor.poll(t+1s,500ms,Boundary::Unknown,true).dme_status==DisplayState::Unavailable);
std::cout<<"PASS OEM observer contract-only: inventory never implies DME permission, observed denial separate from peripheral block; real EWS NOT_RUN\n";
}
