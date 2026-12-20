#include "core58.inc"
#include <functional>
#include <filesystem>
#include <iostream>
#include <sstream>
#include <string>
#include <cmath>
namespace fs = std::filesystem;
using namespace std;

static vector<u8> readfile(const fs::path& p){
 ifstream in(p, ios::binary | ios::ate);
 if(!in || in.tellg() < 0 || in.tellg() > 65536) throw runtime_error("file missing or too large: " + p.string());
 vector<u8> v((size_t)in.tellg());
 in.seekg(0);
 in.read((char*)v.data(), v.size());
 if(!in) throw runtime_error("read failed: " + p.string());
 return v;
}

int main(int argc, char** argv){
 // Usage: ecu_live [rom_32k.bin] [mask_8k.bin]
 fs::path rom_path = (argc >= 2) ? fs::path(argv[1]) : fs::path("7951.bin");
 fs::path mask_path = (argc >= 3) ? fs::path(argv[2]) : fs::path("mask.bin");
 mcs96_device c;
 auto rom = readfile(rom_path), mask = readfile(mask_path);
 if(rom.size() != 32768 || mask.size() != 8192){
  cerr << "Bad image size" << endl;
  return 2;
 }
 copy(rom.begin(), rom.end(), c.mem.begin() + 32768);
 copy(mask.begin(), mask.end(), c.mem.begin() + 8192);
 c.device_reset();
 c.echo = false;
 c.mux_enabled = true;
 c.board.configure(32);
 c.external_p23 = 1;
 // Baseline ADC defaults
 c.analog[0] = 400; c.analog[1] = 222; c.analog[2] = 333; c.analog[3] = 740;
 c.analog[4] = 555; c.analog[5] = 666; c.analog[6] = 777; c.analog[7] = 888;
 c.mux_analog[1] = 300;

 // Dynamic 60-2 crank tooth generator driven by live RPM from engine_physics.py
 double next_edge = 180000.0;
 unsigned half_slot = 1; // 1..120 (teeth 1..58 = 116 half-slots, 117..120 = missing 2 teeth)
 unsigned rev_idx = 0;
 bool p23_drop_pending = false;
 double p23_rise_at = 0.0;
 double cur_rpm = 850.0;

 auto feed_sensors = [&](mcs96_device& dev){
  if(cur_rpm > 40.0){
   // 8,000,000 ticks/s, 120 half-slots per revolution -> ticks per half-slot = 4,000,000 / rpm
   double half_ticks = max(450.0, min(60000.0, 4000000.0 / cur_rpm));
   if((double)dev.cycles >= next_edge){
    if(half_slot <= 116){
     dev.hsi_pin(1, (half_slot % 2) != 0);
    }
    if(half_slot == 3 && (rev_idx % 2) == 1){
     dev.external_p23 = 0;
     p23_drop_pending = true;
     p23_rise_at = next_edge + 7500.0;
    }
    next_edge = max(next_edge + half_ticks, (double)dev.cycles + half_ticks * 0.5);
    half_slot++;
    if(half_slot > 120){
     half_slot = 1;
     rev_idx++;
    }
   }
  } else {
   if(next_edge < (double)dev.cycles) next_edge = (double)dev.cycles + 10000.0;
  }
  if(p23_drop_pending && (double)dev.cycles >= p23_rise_at){
   dev.external_p23 = 1;
   p23_drop_pending = false;
  }
 };

 c.inject = [](mcs96_device& d, void* p){ (*static_cast<function<void(mcs96_device&)>*>(p))(d); };
 function<void(mcs96_device&)> cb = feed_sensors;
 c.context = &cb;

 cout << "{\"ready\":1,\"cycles\":" << c.cycles << "}" << endl;

 string cmd;
 while(cin >> cmd){
  if(cmd == "QUIT") break;
  if(cmd != "STEP"){
   cout << "{\"error\":\"bad_cmd\"}" << endl;
   continue;
  }
  string line;
  if(!getline(cin, line)) break;
  istringstream iss(line);
  unsigned long long step_ticks = 0;
  double rpm = 0.0;
  unsigned a0 = 0, a2 = 0, a3 = 0, m1 = 300, a6 = 360, m0 = 300;
  if(!(iss >> step_ticks >> rpm >> a0 >> a2 >> a3 >> m1)) break;
  if(iss >> a6){ c.analog[6] = a6 & 1023; }
  if(iss >> m0){ c.mux_analog[0] = m0 & 1023; c.analog[7] = m0 & 1023; }
  cur_rpm = max(0.0, min(8000.0, rpm));
  c.analog[0] = a0 & 1023;
  c.analog[2] = a2 & 1023;
  c.analog[3] = a3 & 1023;
  c.mux_analog[1] = m1 & 1023;

  unsigned long long target = c.cycles + step_ticks;
  u8 prev_ios0 = c.ios0 & 0x3f;
  unsigned hso_toggles[6]{};
  unsigned hso_events = 0, cam_peak = 0;
  unsigned long long steps_run = 0;
  while(c.cycles < target && steps_run < 5000000){
   step(c);
   c.board.advance(c.cycles);
   if(c.cam.size() > cam_peak) cam_peak = unsigned(c.cam.size());
   u8 cur_ios0 = c.ios0 & 0x3f;
   if(cur_ios0 != prev_ios0){
    u8 diff = cur_ios0 ^ prev_ios0;
    for(int k = 0; k < 6; k++) if(diff & (1u << k)){ hso_toggles[k]++; hso_events++; }
    prev_ios0 = cur_ios0;
   }
   steps_run++;
  }
  cout << "{\"cycles\":" << c.cycles
       << ",\"steps\":" << steps_run
       << ",\"hso_events\":" << hso_events
       << ",\"pin_toggles\":[" << hso_toggles[0] << "," << hso_toggles[1] << "," << hso_toggles[2]
       << "," << hso_toggles[3] << "," << hso_toggles[4] << "," << hso_toggles[5] << "]"
       << ",\"cam_peak\":" << cam_peak
       << ",\"cd\":" << unsigned(c.mem[0xcd])
       << ",\"ae\":" << unsigned(c.mem[0xae])
       << ",\"d2\":" << unsigned(c.mem[0xd2])
       << ",\"spd\":" << unsigned(c.mem[0x4642])
       << ",\"b6\":" << unsigned(c.mem[0xb6])
       << ",\"r9e\":" << unsigned(c.mem[0x9e])
       << ",\"cf\":" << unsigned(c.mem[0x46cf])
       << ",\"r44de\":" << unsigned(u16(c.mem[0x44de]) | (u16(c.mem[0x44df]) << 8))
       << ",\"r44e2\":" << unsigned(u16(c.mem[0x44e2]) | (u16(c.mem[0x44e3]) << 8))
       << ",\"r4114\":" << int(int16_t(u16(c.mem[0x4114]) | (u16(c.mem[0x4115]) << 8)))
       << ",\"r455a\":" << unsigned(u16(c.mem[0x455a]) | (u16(c.mem[0x455b]) << 8))
       << ",\"r44d8\":" << unsigned(u16(c.mem[0x44d8]) | (u16(c.mem[0x44d9]) << 8))
       << ",\"c1\":" << unsigned(c.mem[0xc1])
       << ",\"pwm\":" << unsigned(c.pwm)
       << ",\"resets\":" << c.resets
       << ",\"wd_resets\":" << c.wd_resets
       << ",\"reset_pc\":" << unsigned(c.reset_pc)
       << ",\"drops\":" << c.capture_drops
       << ",\"overruns\":" << c.overruns
       << ",\"collisions\":" << c.collisions
       << ",\"fault\":" << (c.resets || c.capture_drops || c.overruns || c.collisions ? 1 : 0)
       << "}" << endl;
 }
 return 0;
}
