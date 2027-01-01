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
// Exact early 276 control experiment, no calibration changes or serial traffic.
int main(int argc, char** argv) {
    if (argc != 4) return 2;
    const string mode = argv[3];
    if (mode != "drive" && mode != "crank") return 2;
    istringstream input(mode == "drive" ?
        "SET_COOLANT 85\nSLOT 25\nSTART_ENGINE\nSLOT 50\nSLOT 100\nSLOT 300\nSET_PEDAL 30\nSET_LOAD 35\nSLOT 100\nSLOT 150\nSET_PEDAL 0\nSET_LOAD 0\nSLOT 100\nSTOP_ENGINE\nSLOT 100\nBYE\n" :
        "SET_COOLANT 85\nSET_FAULT crank 1\nSTART_ENGINE\nSLOT 50\nSLOT 125\nSLOT 25\nSET_FAULT crank 0\nSTART_ENGINE\nSLOT 50\nSLOT 300\nBYE\n");
    auto* previous = cin.rdbuf(input.rdbuf());
    const int result = f17::run(argv[1], "", argv[2], "m43b16,42c0,5fe0,4700,4bb0,17h", true);
    cin.rdbuf(previous);
    return result;
}
