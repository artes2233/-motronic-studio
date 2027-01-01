// Bounded initial-instruction check, not an engine-start test.
// Uses repository CPU unchanged. No external device reply is fabricated.
#include <algorithm>
#include <array>
#include <cstdint>
#include <fstream>
#include <functional>
#include <iostream>
#include <iterator>
#include <stdexcept>
#include <string>
#include <vector>
using namespace std;
using u8=uint8_t; using u16=uint16_t; using u64=uint64_t;
#include "../worker12/core51.inc"
static vector<u8> read(const string& path) {
    ifstream f(path,ios::binary); if(!f) throw runtime_error("missing image");
    return {istreambuf_iterator<char>(f),istreambuf_iterator<char>()};
}
struct PeripheralStop { const char* kind; };
int main(int argc,char** argv) {
    if(argc!=3) return 2;
    try {
        auto rom=read(argv[1]), mask=read(argv[2]);
        if(mask.size()!=8192) throw runtime_error("wrong mask");
        Cpu51 c;
        string layout;
        if(rom.size()==32768) {
            layout="legacy32";
            copy(mask.begin(),mask.end(),c.code.begin());
            copy(rom.begin()+8192,rom.end(),c.code.begin()+8192);
            copy(rom.begin(),rom.end(),c.code.begin()+32768);
        } else if(rom.size()==65536 && equal(mask.begin(),mask.end(),rom.begin())) {
            layout="full64";
            c.code=rom;
        } else throw runtime_error("unverified layout");
        const auto original=c.code;
        c.onIn=[](u16)->u8{throw PeripheralStop{"external_read"};};
        uint64_t writes=0;
        // Capture output attempts only. No external device behavior or reply.
        c.onOut=[&](u16,u8){++writes;};
        c.onSerial=[](u8){throw PeripheralStop{"serial"};};
        c.reset();
        uint64_t steps=0;
        string stop="budget";
        try {for(;steps<1000000 && c.now<1000000; ++steps) {
            c.step(); if(c.bad){stop="unsupported_instruction"; break;}
        }} catch(const PeripheralStop& e){stop=e.kind;}
        if(c.code!=original) throw runtime_error("program image changed");
        cout<<"layout="<<layout<<" completed_steps="<<steps<<" machine_cycles="<<c.now
            <<" ignored_external_writes="<<writes<<" stop="<<stop<<" image_unchanged=yes engine_start=NOT_RUN\n";
        return steps>0?0:1;
    } catch(const exception& e) {cerr<<e.what()<<"\n";return 1;}
}
