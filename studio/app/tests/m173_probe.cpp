// Build with g++ -std=c++17 -O2 m173_probe.cpp -o probe
#include <algorithm>
#include <array>
#include <cstdint>
#include <functional>
#include <iostream>
#include <string>
#include <vector>
using namespace std;
using u8=uint8_t; using u16=uint16_t; using u64=uint64_t;
namespace f17 {
#include "../../../tools/worker12/core51.inc"
}
#include "../../../tools/worker12/m173_reads.inc"
int main(){return m173_reads::run(cin,cout);}
