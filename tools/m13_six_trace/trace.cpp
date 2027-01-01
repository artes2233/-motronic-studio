// Offline test harness for the M1.3 six-cylinder hypothesis. Never opens a serial port.
#include <algorithm>
#include <array>
#include <cstdint>
#include <fstream>
#include <functional>
#include <iostream>
#include <map>
#include <set>
#include <stdexcept>
#include <string>
#include <vector>
using namespace std;
using u8=uint8_t; using u16=uint16_t; using u64=uint64_t;
#include "../worker12/core51.inc"

static vector<u8> readfile(const char* path, size_t n) {
    ifstream in(path,ios::binary);
    vector<u8> data(n);
    if(!in.read(reinterpret_cast<char*>(data.data()), n)||in.peek()!=EOF)
        throw runtime_error("wrong input size");
    return data;
}
struct State {string name; int rpm; u8 throttle,air,ect;};
int main(int argc,char** argv) try {
    if(argc!=4)throw runtime_error("usage: trace image mask aba|control");
    const string variant=argv[3];
    if(variant!="aba" && variant!="control")throw runtime_error("unknown variant");
    const bool change=variant=="aba";
    const auto rom=readfile(argv[1],32768), mask=readfile(argv[2],8192);
    Cpu51 c;
    copy(mask.begin(),mask.end(),c.code.begin());
    copy(rom.begin()+8192,rom.end(),c.code.begin()+8192);
    copy(rom.begin(),rom.end(),c.code.begin()+32768);
    c.pull5=0xef;
    map<u16,unsigned> unknown;
    unsigned p12=0,p13=0,p15=0,other=0;
    u8 switches=0;
    c.onPin=[&](int pin,bool high){
        if(high){p12+=pin==2;p13+=pin==3;p15+=pin==5;}
    };
    c.onIn=[&](u16 addr)->u8{if(addr==0xa040)return switches; ++other;++unknown[addr];return 0;};
    vector<bool> seen(65536);
    c.seen=&seen;
    c.reset();
    double fall=0,rise=0;
    int tooth=0;
    for(const State& s:vector<State>{
            {"key",0,1,28,58},{"crank",240,1,28,58},{"idle",880,1,43,58},
            {"settle",2400,3,95,58},{"settle2",2400,3,95,58},{"settle3",2400,3,95,58},
            {"part",2400,3,95,58},{"switch",2400,u8(change?2:3),95,58},{"part2",2400,3,95,58},
            {"load",2400,3,u8(change?148:95),58},{"part3",2400,3,95,58},
            {"cool",2400,3,95,u8(change?175:58)},{"part4",2400,3,95,58},
            {"speed",change?3200:2400,3,95,58},{"part5",2400,3,95,58}}){
        switches=0x1c|s.throttle;
        c.adc={s.air,192,158,s.ect,35,95,0,0};
        const u64 start=c.now,end=start+800000,settled=start+400000;
        p12=p13=p15=other=0;
        map<pair<u16,u16>,int> reads;
        bool sampled=false;
        // A single end-of-window sample can catch a temporary RAM value.
        array<u8,399> values38{};
        size_t samples=0;
        while(c.now<end){
            if(s.rpm){
                if(!fall)fall=c.now+1000;
                if(rise>0 && c.now>=rise){c.crank(true);rise=0;}
                if(c.now>=fall){
                    double pitch=1e6/s.rpm;
                    c.crank(false);rise=fall+pitch/2;tooth=(tooth+1)%58;
                    fall+=tooth?pitch:3*pitch;
                }
            }
            if(!sampled&&c.now>=settled){
                sampled=true;
                p12=p13=p15=other=0;
                unknown.clear();
                fill(seen.begin(),seen.end(),false);
            }
            if(sampled && samples<values38.size() && c.now>=settled+1000*(samples+1)){
                values38[samples]=c.ram[0x38];
                ++samples;
            }
            const u16 pc=c.pc; const u8 op=c.code[pc];
            if(sampled && (op==0x93||op==0x83)){
                const u16 addr=u16(c.sfr[Cpu51::ACC]+(op==0x93?c.dptr():pc+1));
                if(addr>=0x2000)++reads[{pc,addr}];
            }
            c.step();
            if(c.bad)throw runtime_error("unimplemented instruction at "+to_string(pc));
        }
        if(samples!=values38.size())throw runtime_error("incomplete RAM window");
        sort(values38.begin(),values38.end());
        cout<<"S "<<s.name<<" "<<s.rpm<<" "<<int(c.ram[0x3b])<<" "<<int(c.ram[0x40])
            <<" "<<int(c.ram[0x38])<<" "<<int(c.ram[0x28])<<" "<<int(c.ram[0x50])
            <<" "<<p12<<" "<<p13<<" "<<p15<<" "<<other<<" "<<c.pc<<" "<<int(values38[199])<<"\n";
        for(auto [a,n]:unknown) cout<<"U "<<a<<" "<<n<<"\n";
        for(auto [key,count]:reads){
            if(!seen[key.second])throw runtime_error("MOVC not confirmed by core");
            cout<<"R "<<key.first<<" "<<key.second<<" "<<count<<"\n";
        }
    }
    return 0;
} catch(const exception& e){cerr<<e.what()<<'\n';return 1;}
