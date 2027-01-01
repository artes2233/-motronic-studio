#pragma once
#include <algorithm>
#include <array>
#include <cstdint>
#include <fstream>
#include <functional>
#include <iterator>
#include <stdexcept>
#include <string>
#include <vector>
namespace motronic::m43::cpu {
using std::array; using std::vector; using std::function; using std::swap;
using u8=std::uint8_t; using u16=std::uint16_t; using u64=std::uint64_t;
#include "../worker12/core51.inc"
enum class Stop { Ready, Budget, UnsupportedOpcode, ExternalInput, SerialInput, SerialOutput, UnmodeledCpuPeripheral };
struct Status { Stop reason=Stop::Ready; u64 instructions=0, machineCycles=0, outputAttempts=0; bool imageUnchanged=true; };
inline const char* name(Stop s) {
    switch(s) {
    case Stop::Ready:return "READY";
    case Stop::Budget:return "BUDGET";
    case Stop::UnsupportedOpcode:return "UNSUPPORTED_OPCODE";
    case Stop::ExternalInput:return "EXTERNAL_INPUT_UNAVAILABLE";
    case Stop::SerialInput:return "SERIAL_INPUT_UNAVAILABLE";
    case Stop::SerialOutput:return "SERIAL_OUTPUT_UNAVAILABLE";
    case Stop::UnmodeledCpuPeripheral:return "CPU_PERIPHERAL_UNAVAILABLE";
    }
    return "UNKNOWN";
}
inline vector<u8> readFile(const std::string& path) {
    std::ifstream in(path,std::ios::binary);
    if(!in)throw std::runtime_error("image missing");
    vector<u8> bytes{std::istreambuf_iterator<char>(in),std::istreambuf_iterator<char>()};
    if(in.bad())throw std::runtime_error("image read failed");
    return bytes;
}
inline vector<u8> assemble(const vector<u8>& rom,const vector<u8>& mask) {
    if(mask.size()!=8192)throw std::invalid_argument("mask must be 8 KiB");
    if(rom.size()==65536 && std::equal(mask.begin(),mask.end(),rom.begin()))return rom;
    if(rom.size()!=32768)throw std::invalid_argument("unverified image layout");
    vector<u8> out(65536,0xFF);
    std::copy(mask.begin(),mask.end(),out.begin());
    std::copy(rom.begin()+8192,rom.end(),out.begin()+8192);
    std::copy(rom.begin(),rom.end(),out.begin()+32768);
    return out;
}
// Isolated CPU lifecycle. No hardware transport, no external device responses.
// State-changing I/O remains unavailable; output attempts are only counted.
class Session {
    struct Halt { Stop reason; };
    const vector<u8> code_;
    Cpu51 cpu_;
    Status status_;
public:
    Session(const vector<u8>& rom,const vector<u8>& mask) : code_(assemble(rom,mask)) { powerCycle(); }
    Session(const Session&)=delete;
    Session& operator=(const Session&)=delete;
    void powerCycle() {
        cpu_=Cpu51{};
        cpu_.standard_timer01=true;
        cpu_.code=code_;
        status_={};
        cpu_.onIn=[](u16)->u8{throw Halt{Stop::ExternalInput};};
        cpu_.onSerialRead=[]()->u8{throw Halt{Stop::SerialInput};};
        cpu_.onSerial=[](u8){throw Halt{Stop::SerialOutput};};
        cpu_.onOut=[this](u16,u8){++status_.outputAttempts;};
        cpu_.reset();
    }
    Status status()const{return status_;}
    Status run(u64 maxSteps) {
        if(status_.reason!=Stop::Ready&&status_.reason!=Stop::Budget)return status_;
        status_.reason=Stop::Budget;
        try {
            for(u64 count=0;count<maxSteps;++count) {
                cpu_.step();
                if(cpu_.bad){status_.reason=Stop::UnsupportedOpcode;break;}
                ++status_.instructions;
            }
        } catch(const Halt& e){status_.reason=e.reason;}
          catch(const std::runtime_error&){status_.reason=Stop::UnmodeledCpuPeripheral;}
        status_.machineCycles=cpu_.now;
        status_.imageUnchanged=(cpu_.code==code_);
        if(!status_.imageUnchanged)throw std::logic_error("ROM changed");
        return status_;
    }
};
}
