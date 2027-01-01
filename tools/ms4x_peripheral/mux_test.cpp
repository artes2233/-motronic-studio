#include "mux.hpp"
#include <cassert>
#include <iostream>
using namespace ms4x;
int main(){
std::array<std::optional<double>,8> input;
for(unsigned i=0;i<8;i++)input[i]=0.25+i*0.5;
for(unsigned i=0;i<8;i++){
auto out=sample(false,i&4,i&2,i&1,input,5);
assert(out.state==State::Connected && out.channel==i && out.voltage==input[i]);
auto off=sample(true,i&4,i&2,i&1,input,5);
assert(off.state==State::Disconnected&&!off.channel&&!off.voltage);}
assert(package_pin[1]==14 && package_pin[2]==15 && package_pin[3]==12);
assert(documented_roles[1]==Role::IntakeAir&&documented_roles[2]==Role::Oil&&documented_roles[3]==Role::Coolant);
input[3]=std::nullopt;auto out=sample(false,false,true,true,input,5);
assert(out.state==State::UnknownInput&&out.channel==3&&!out.voltage);
input[3]=6;assert(sample(false,false,true,true,input,5).state==State::UnknownInput);
std::cout<<"PASS ideal MC74HC4851A 8 channels, inhibit, absent and out-of-range input, documented pin roles; CPU connection NOT_RUN\n";
}
