#include "logical_io_window.inc"
#include "iac_window.h"
#include <cstdlib>
#include <string>
static void require(bool b){if(!b) std::abort();}
static std::string contents(std::FILE *f){
 std::rewind(f);std::string s;int ch;
 while((ch=std::fgetc(f))!=EOF)s.push_back(static_cast<char>(ch));
 return s;
}
int main(){
 auto f=std::tmpfile();require(f!=nullptr);
 LogicalIoWindow w;
 const std::uint8_t payload[]{1,2,3,220,6};
 w.begin(480000);w.fuel(480009,480005,479973,payload);
 w.latch(480001,0);w.latch(480015,17);w.hso(480007,2,0,1);w.hso(960000,1,1,0);
 require(w.emit(f,1,960000));
 w.begin(960000);require(w.emit(f,2,1440000));
 require(contents(f)=="J2 1 480000 960000 1 480009 480005 479973 1 2 3 220 6 2 480015 17 1 1 960000 1 0\n"
                      "J2 2 960000 1440000 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0\n");
 std::fclose(f);
 w.begin(5);w.fuel(10,9,2,payload);require(!w.valid);
 w.begin(5);w.latch(4,0);require(!w.valid);
 w.begin(5);w.hso(6,3,0,1);require(!w.valid);
 w.begin(5);w.hso(6,2,1,1);require(!w.valid);
 w.begin(5);w.latch(8,0);w.latch(7,0);require(!w.valid);
 w.begin(5);for(unsigned i=0;i<=LogicalIoWindow::Limit;++i)w.latch(5,0);require(!w.valid&&w.latchWrites==65535);
 iac_trace::Window i;
 i.begin(100,8);i.observe(102,8,12,iac_trace::CAM);i.observe(105,12,4,iac_trace::DIRECT);
 i.observe(107,4,8,iac_trace::CAM);i.observe(109,8,0,iac_trace::CAM);
 require(i.finish(112,0)&&i.channels[0].high==5&&i.channels[1].high==7);
 require(i.channels[1].falls[iac_trace::DIRECT]==1);
 i.begin(115,0);i.observe(116,0,0,iac_trace::RESET);require(!i.finish(120,0));
 std::puts("PASS logical actuator windows: exact receipt, distinct channels, boundary ticks, faults and reset");
}
