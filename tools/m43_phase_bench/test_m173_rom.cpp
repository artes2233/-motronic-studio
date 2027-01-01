#include "m173_rom_image.hpp"
#include <cassert>
#include <iostream>
#include <iterator>
#include <vector>
int main(int argc,char**argv){
    assert(argc==5);
    for(int i=1;i<=3;i++){
        motronic::m43::Rom64 rom(argv[i]);
        std::ifstream f(argv[i],std::ios::binary);
        std::vector<unsigned char> b((std::istreambuf_iterator<char>(f)),{});
        assert(b.size()==rom.size());
        for(size_t a=0;a<b.size();++a)assert(rom.at(a)==b[a]);
        bool rejected=false;try{rom.at(65536);}catch(const std::out_of_range&){rejected=true;}assert(rejected);
        std::cout<<"PASS "<<argv[i]<<": all 65536 file offsets, no truncation, bounds checked\n";
    }
    bool rejected=false;try{motronic::m43::Rom64 wrong(argv[4]);}catch(const std::runtime_error&){rejected=true;}assert(rejected);
    std::cout<<"PASS 32 KiB image rejected by 64 KiB importer; CPU NOT RUN\n";
}
