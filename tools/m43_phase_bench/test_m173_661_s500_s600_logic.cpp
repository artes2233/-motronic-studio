#include "m173_661_s500_s600_logic.hpp"
#include <iostream>
#include <stdexcept>
using namespace motronic::m43;
using Gate=board661::IgnitionDriveS600S500;
using D=Gate::Drive;
using N=Gate::BaseCurrent;
static void check(bool ok,const char* message){if(!ok)throw std::logic_error(message);}
int main(){
    Gate model(Board::M173_661);
    Gate::Inputs i;
    check(model.evaluate(i).baseCommand[0]==D::Unknown,"missing power");
    i.powered=true;
    i.t730Clear=true;
    for(bool p:{false,true}){
        i.p15=p;
        auto r=model.evaluate(i);
        check(r.ts==p && r.zdg==!p && r.nrsLevel==!p,"documented inversion");
        check(r.baseCommand[0]==D::Unknown,"raw NRS level must not imply polarity");
    }
    i.t730Clear=false;
    check(!model.evaluate(i).ts && !model.evaluate(i).nrsLevel,"shunted path unknown");
    i.t730Clear.reset();
    check(!model.evaluate(i).zdg,"unknown T730");
    const Gate::Level levels[]={false,true,{}};
    unsigned checked=0;
    // Cartesian truth table for each of the four separate driver channels.
    for(unsigned c=0;c<4;++c){
        for(auto n:{N::Unknown,N::Disabled,N::Enabled})
          for(auto en:levels) for(auto line:levels){
            i.nrs=n;i.en11=en;i.selectHigh.fill(true);i.selectHigh[c]=line;
            const auto r=model.evaluate(i);
            D expected=D::Unknown;
            if(n==N::Disabled || en==false || line==true) expected=D::Inactive;
            if(n==N::Enabled && en==true && line==false) expected=D::Active;
            check(r.baseCommand[c]==expected,"driver truth table");
            for(unsigned d=0;d<4;++d)if(d!=c)
                check(r.baseCommand[d]==D::Inactive,"channel isolation");
            ++checked;
          }
    }
    // Multiple selected inputs are not auto-assigned to cylinder pairs.
    i.en11=true;i.nrs=N::Enabled;i.selectHigh={false,true,false,true};
    auto r=model.evaluate(i);
    check(r.baseCommand==std::array<D,4>{D::Active,D::Inactive,D::Active,D::Inactive},"explicit selection");
    i.nrs=N::Unknown;
    check(model.evaluate(i).baseCommand[0]==D::Unknown,"unqualified base current gate");
    i.powered=false;
    check(model.evaluate(i).baseCommand[0]==D::Unknown,"power-off electrical state not modeled");
    i.powered=true;
    Gate wrong(Board::M173_660);
    check(wrong.evaluate(i).baseCommand[0]==D::Unknown && !wrong.evaluate(i).ts,"660 isolation");
    Gate earlier(Board::Late277);
    check(earlier.evaluate(i).baseCommand[0]==D::Unknown,"277 isolation");
    std::cout<<"PASS 661 S500/S600 conditional gate "<<checked<<" channel cases, power/reset/board isolation; physical spark UNMEASURED\n";
}
