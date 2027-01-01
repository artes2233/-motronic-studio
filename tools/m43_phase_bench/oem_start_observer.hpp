#pragma once
#include "start_status_monitor.hpp"
namespace motronic::m43 {
// Read-only inventory of a verified OEM session. No secrets, identifiers of
// keys, bytes of messages or commands. "Present" is not evidence of pairing.
enum class Evidence { Unknown, Absent, Present };
enum class Variant { Unknown, II, III };
enum class Boundary { Unknown, ExternalPeripheral, SerialBoundary, InstructionBudget, Other };
struct OemChainEvidence {
    std::string session;
    std::uint64_t sequence=0;
    MonoTime received{};
    ReadOrigin origin=ReadOrigin::Unqualified;
    bool complete=false;
    Variant variant=Variant::Unknown;
    Evidence dme=Evidence::Unknown, ews=Evidence::Unknown, key=Evidence::Unknown,
             ring=Evidence::Unknown, transceiver=Evidence::Unknown,
             matched=Evidence::Unknown, source=Evidence::Unknown;
};
class IOemChainReader {
public:
    virtual ~IOemChainReader()=default;
    virtual std::optional<OemChainEvidence> read_chain()=0;
};
struct OemPresentation {
    OemChainEvidence inventory{};
    DisplayState dme_status=DisplayState::Unavailable;
    Boundary boundary=Boundary::Unknown;
    bool rom_artifact_present=false;
};
class OemStartObserver {
    StartStatusMonitor dme_;
    IOemChainReader* const chain_;
    std::string session_;
    MonoTime opened_{}, last_time_{};
    std::uint64_t last_sequence_=0;
public:
    OemStartObserver(IStartStatusReader* dme=nullptr, IOemChainReader* chain=nullptr):dme_(dme),chain_(chain){}
    void open(std::string session,MonoTime opened){session_=std::move(session);opened_=last_time_=opened;last_sequence_=0;dme_.open_session(session_,opened);}
    void close(){session_.clear();last_sequence_=0;dme_.close();}
    OemPresentation poll(MonoTime now,std::chrono::milliseconds ttl,Boundary boundary,bool original_rom){
        OemPresentation out{};out.boundary=boundary;out.rom_artifact_present=original_rom;
        if(session_.empty()||now<opened_||ttl.count()<=0)return out;
        out.dme_status=dme_.poll(now,ttl); // qualified DME report, not an EWS-side indication
        if(!chain_)return out;
        std::optional<OemChainEvidence> c;
        try{c=chain_->read_chain();}catch(...){return out;}
        if(!c||c->session!=session_||c->origin!=ReadOrigin::QualifiedLiveDiagnostic||
           !c->complete||c->sequence<=last_sequence_||c->received<opened_||
           c->received<last_time_||c->received>now||now-c->received>ttl)return out;
        last_time_=c->received;last_sequence_=c->sequence;
        // Inventory facts are displayed independently; no promotion of status.
        out.inventory=*c;return out;
    }
};
inline const char* display(DisplayState s){
    switch(s){case DisplayState::ReportedAllowed:return "REPORTED_ALLOWED";
    case DisplayState::ReportedDenied:return "REPORTED_DENIED";default:return "UNAVAILABLE";}
}
inline const char* evidence(Evidence e){
    switch(e){case Evidence::Present:return "PRESENT";case Evidence::Absent:return "ABSENT";default:return "UNKNOWN";}
}
inline const char* boundary_name(Boundary b){
    switch(b){case Boundary::ExternalPeripheral:return "UNMODELED_PERIPHERAL";
    case Boundary::SerialBoundary:return "UNVERIFIED_SERIAL_BOUNDARY";
    case Boundary::InstructionBudget:return "INSTRUCTION_BUDGET";
    case Boundary::Other:return "OTHER";default:return "UNKNOWN";}
}
}
