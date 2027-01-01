#include <array>
#include <deque>
#include <algorithm>
#include <cmath>
#include <cstdint>
#include <fstream>
#include <functional>
#include <iomanip>
#include <iostream>
#include <map>
#include <cassert>
#include <memory>
#include <stdexcept>
#include <cstdio>
#include <sstream>
#include <string>
#include <vector>
#include <cstdlib>
#include <cstring>
using u8=uint8_t;using u16=uint16_t;using u32=uint32_t;using u64=uint64_t;
using namespace std;
static vector<u8> load_file(const string& path, size_t expect) {
    ifstream f(path, ios::binary);
    if (!f) throw runtime_error("cannot open " + path);
    vector<u8> buf((istreambuf_iterator<char>(f)), istreambuf_iterator<char>());
    if (buf.size() != expect) throw runtime_error("bad size for " + path);
    return buf;
}
static string to_hex(const vector<u8>& v) {
    ostringstream os;
    for (u8 b : v) os << hex << setw(2) << setfill('0') << static_cast<unsigned>(b);
    return os.str();
}
#include "../worker12/plant_m50.inc"
#include "../worker12/commands.inc"
#include "../worker12/m17.inc"
// Reject unimplemented V12 profiles before any CPU instruction or plant setup.
int main(int argc,char**argv){
    if(argc!=4)return 2;
    const string mode=argv[3];
    if(mode=="reject"){
        f17::Owner o;
        try {
            // Only tests unsupported model name. No V12 map scale, engine, or I/O is invented.
            o.init(argv[1],"",argv[2],"m70,4296,53ca,0,0,17h");
        } catch(const runtime_error& e) {
            if(string(e.what())!="unsupported four-cylinder engine profile: m70"||o.c.now!=0)return 1;
            cout<<"PASS m70 unsupported model rejected before CPU execution\n";
            return 0;
        }
        return 1;
    }
    if(mode!="control")return 2;
    // Known early Bosch 520/M40 calibration layout. Positive regression on
    // an existing supported profile, not a V12 engine simulation.
    istringstream input(
         "SET_COOLANT 85\nSLOT 25\nSTART_ENGINE\nSLOT 50\nSLOT 100\nSLOT 300\nSET_PEDAL 30\nSET_LOAD 35\nSLOT 250\nSET_PEDAL 0\nSET_LOAD 0\nSLOT 100\nSTOP_ENGINE\nSLOT 100\nBYE\n");
    auto* previous=cin.rdbuf(input.rdbuf());
    const int result=f17::run(argv[1],"",argv[2],"m40b18,42d0,5ba0,4720,48c8,17h");
    cin.rdbuf(previous);
    return result;
}
