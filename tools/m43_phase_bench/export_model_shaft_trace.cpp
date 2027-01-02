#include "m43_model_shaft_trace.hpp"
#include <fstream>
#include <iomanip>
#include <iostream>
#include <locale>
#include <regex>
#include <sstream>
#include <vector>

using namespace motronic::m43;
namespace {
constexpr std::uint64_t maxClock=1000000000000ULL;
constexpr std::size_t maxEdges=1000000;
std::uint64_t readUnsigned(const std::string& s) {
    static const std::regex integer("[0-9]{1,13}");
    if(s.size()>13||!std::regex_match(s,integer))throw std::invalid_argument("integer required");
    const auto n=std::stoull(s);
    if(n>maxClock)throw std::invalid_argument("integer out of range");
    return n;
}
double readNumber(const std::string& s) {
    // Decimal numeric data, independent of the workstation locale.
    static const std::regex decimal("[+-]?[0-9]+(\\.[0-9]+)?([eE][+-]?[0-9]+)?");
    if(s.size()>32||!std::regex_match(s,decimal))
        throw std::invalid_argument("number required");
    std::istringstream in(s);in.imbue(std::locale::classic());
    double n;in>>n;
    if(!in||!in.eof()||!std::isfinite(n))throw std::invalid_argument("nonfinite number");
    return n;
}
ModelRpmSample readRow(std::string line,const std::string& run) {
    if(line.size()>64)throw std::invalid_argument("sample row too long");
    if(!line.empty()&&line.back()=='\r')line.pop_back();
    const auto p=line.find(','),q=p==std::string::npos?p:line.find(',',p+1);
    if(p==std::string::npos||q==std::string::npos||line.find(',',q+1)!=std::string::npos)
        throw std::invalid_argument("expected sequence,time_us,rpm");
    return {run,readUnsigned(line.substr(0,p)),readUnsigned(line.substr(p+1,q-p-1)),readNumber(line.substr(q+1))};
}
bool identity(const std::string& s) {
    return std::regex_match(s,std::regex("[A-Za-z0-9][A-Za-z0-9._:-]{0,79}"));
}
}

int main(int argc,char** argv) {
    try {
        if(argc!=6)throw std::invalid_argument("usage: shaft_reference RUN CLOCK CAM_RISE_DEG CAM_WIDTH_DEG rpm_samples.csv");
        std::cout.imbue(std::locale::classic());
        const std::string run=argv[1],clock=argv[2];
        if(!identity(run)||!identity(clock))throw std::invalid_argument("run or clock id");
        const auto rise=readNumber(argv[3]),width=readNumber(argv[4]);
        std::ifstream input(argv[5]);
        if(!input)throw std::invalid_argument("cannot open samples file");
        std::string line;
        if(!std::getline(input,line))throw std::invalid_argument("empty file");
        if(!line.empty()&&line.back()=='\r')line.pop_back();
        if(line!="sequence,time_us,rpm"||!std::getline(input,line))throw std::invalid_argument("sample header or anchor");
        const auto anchor=readRow(line,run);
        ModelShaftTrace trace(anchor,rise,width);
        std::vector<SensorEdge> events;
        auto end=anchor.time_us;
        std::size_t rows=1;
        while(std::getline(input,line)) {
            if(++rows>100001)throw std::invalid_argument("too many model samples");
            const auto sample=readRow(line,run);
            const auto window=trace.append(sample);
            if(window.edges.size()>maxEdges-events.size())throw std::invalid_argument("too many edges");
            events.insert(events.end(),window.edges.begin(),window.edges.end());
            end=sample.time_us;
        }
        if(!input.eof()||end==anchor.time_us)throw std::invalid_argument("incomplete samples");
        // Serialize only after validating the entire contiguous model input.
        // Clock coordinates are model-relative microseconds, not wall time
        // or CPU cycles. The caller labels the shared clock explicitly.
        std::cout<<std::setprecision(17)
            <<"{\n\"format\":\"m43-logical-shaft-v1\",\"source\":\"MODEL_INTERPOLATED\","
            <<"\"profile\":\"M43_LOGICAL_60_2\",\"run\":\""<<run<<"\",\"clock\":\""<<clock<<"\","
            <<"\"from_us\":"<<anchor.time_us<<",\"to_us\":"<<end<<","
            <<"\"channels\":[\"CKP\",\"CMP\"],"
            <<"\"logical_cam\":{\"rise_deg\":"<<rise<<",\"width_deg\":"<<width<<"},\"edges\":[\n";
        for(std::size_t i=0;i<events.size();++i) {
            const auto& e=events[i];
            if(i)std::cout<<",\n";
            std::cout<<"["<<static_cast<double>(anchor.time_us)+e.us<<",\""
                <<(e.sensor==Sensor::crank?"CKP":"CMP")<<"\","<<(e.high?"true":"false")<<"]";
        }
        std::cout<<"\n]}\n";
        if(!std::cout)throw std::runtime_error("output write error");
        return 0;
    } catch(const std::exception& e) {
        std::cerr<<"MODEL_REFERENCE_ERROR: "<<e.what()<<"\n";
        return 2;
    }
}
