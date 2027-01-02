#include "m173_661_coil_monitor.hpp"
#include <charconv>
#include <iostream>
#include <sstream>
#include <string>
using namespace motronic::m43;
using Monitor=board661::CoilMonitor;
static Monitor::Level level(const std::string& s){
    if(s=="?")return {};
    if(s=="0" || s=="1")return s=="1";
    throw std::invalid_argument("expected 0, 1 or ?");
}
static void check(bool ok){if(!ok)throw std::logic_error("self-test failed");}
static void selfTest(){
    constexpr auto b=Board::M173_661;
    for(unsigned channel=0;channel<4;++channel){
        Monitor probe(b);
        Monitor::Frame f{0,true,{true,true,true,true}};
        probe.observe(f);
        f.us=1;
        f.inHigh[channel]=false;
        probe.observe(f);
        f.us=5;
        f.inHigh[channel]=true;
        probe.observe(f);
        for(unsigned j=0;j<4;++j){
            auto r=probe.result(j+1);
            check(r.completed==unsigned(j==channel) && r.totalUs==(j==channel?4:0) && !r.incomplete);
        }
    }
    Monitor m(b);
    check(m.result(1).unobserved);
    m.observe({0,true,{true,true,true,false}});
    m.observe({1,true,{false,true,false,true}});
    check(m.result(1).incomplete && !m.result(1).completed);
    m.observe({8,true,{true,false,std::nullopt,true}});
    m.observe({11,true,{true,true,true,false}});
    m.observe({15,false,{true,true,true,true}});
    check(m.result(1).completed==1 && m.result(1).totalUs==7 && !m.result(1).incomplete);
    check(m.result(2).completed==1 && m.result(2).totalUs==3);
    check(!m.result(3).completed && m.result(3).incomplete);
    check(m.result(4).completed==1 && m.result(4).totalUs==4 && m.result(4).incomplete);
    Monitor gate(b);
    gate.observe({0,false,{true,true,true,true}});
    gate.observe({1,false,{false,true,true,false}});
    gate.observe({3,true,{false,true,true,false}});
    gate.observe({9,false,{false,true,true,false}});
    gate.observe({10,false,{true,false,false,true}});
    gate.observe({12,true,{true,false,false,true}});
    gate.observe({20,false,{true,false,false,true}});
    for(unsigned i=1;i<=4;++i){
        const auto r=gate.result(i);
        check(!r.incomplete && r.completed==1 && r.totalUs==((i==1 || i==4)?6:8));
    }
    Monitor disabled(b);
    disabled.observe({0,false,{true,true,true,true}});
    disabled.observe({1,false,{false,false,false,false}});
    disabled.observe({2,false,{true,true,true,true}});
    for(unsigned i=1;i<=4;++i)check(!disabled.result(i).completed);
    Monitor switchOver(b);
    switchOver.observe({0,false,{false,true,true,true}});
    switchOver.observe({3,true,{false,true,true,true}});
    switchOver.observe({8,true,{true,false,true,true}});
    switchOver.observe({12,false,{true,true,true,true}});
    check(switchOver.result(1).totalUs==5 && switchOver.result(2).totalUs==4);
    Monitor onlyEnable(b);
    for(unsigned i=0;i<6;++i)onlyEnable.observe({i,bool(i%2),{}});
    for(unsigned i=1;i<=4;++i)check(onlyEnable.result(i).unobserved && !onlyEnable.result(i).completed);
    Monitor unknown(b);
    unknown.observe({1,true,{true,true,true,true}});
    unknown.observe({2,true,{false,false,false,false}});
    unknown.observe({3,std::nullopt,{}});
    unknown.observe({4,true,{true,true,true,true}});
    for(unsigned i=1;i<=4;++i)check(unknown.result(i).incomplete&&!unknown.result(i).completed);
    for(auto t:{15,14}){
        try{m.observe({TimeUs(t),true,{}});check(false);}catch(const std::invalid_argument&){}
    }
    try{Monitor wrong(Board::M173_660);check(false);}catch(const std::invalid_argument&){}
}
int main(int argc,char** argv)try{
    selfTest();
    if(argc==2 && std::string(argv[1])=="--test"){std::cout<<"S500 synthetic tests PASS\n";return 0;}
    if(argc!=1)return 2;
    Monitor m(Board::M173_661);
    std::string line;
    unsigned rows=0;
    while(std::getline(std::cin,line)){
        if(!line.empty()&&line.back()=='\r')line.pop_back();
        if(!rows++){if(line!="us,en11,in19,in18,in17,in16")return 3;continue;}
        std::istringstream row(line);
        std::array<std::string,6> fields;
        for(auto& f:fields)if(!std::getline(row,f,','))return 4;
        if(!row.eof())return 4;
        TimeUs t=0;
        auto end=fields[0].data()+fields[0].size();
        auto res=std::from_chars(fields[0].data(),end,t);
        if(res.ec!=std::errc{} || res.ptr!=end)return 5;
        m.observe({t,level(fields[1]),{level(fields[2]),level(fields[3]),level(fields[4]),level(fields[5])}});
    }
    if(rows<3 || !std::cin.eof() || std::cin.bad())return 6;
    std::cout<<"channel,coverage,complete_pairs,total_us,first_on_us,first_off_us,spark\n";
    for(unsigned i=1;i<=4;++i){
        auto r=m.result(i);
        std::cout<<i<<','<<(r.unobserved?"UNOBSERVED":r.incomplete?"PARTIAL":"OBSERVED")<<',';
        if(!r.unobserved)std::cout<<r.completed;
        std::cout<<',';
        if(!r.unobserved)std::cout<<r.totalUs;
        std::cout<<',';
        if(r.firstOn)std::cout<<*r.firstOn;
        std::cout<<',';
        if(r.firstOff)std::cout<<*r.firstOff;
        std::cout<<",UNMEASURED\n";
    }
}catch(const std::exception& e){std::cerr<<e.what()<<'\n';return 7;}
