#include "core58.inc"
#include <iostream>
#include <cstdlib>
static void require(bool condition,const char* name) {
 if(!condition) {std::cerr<<"FAIL "<<name<<"\n";std::exit(1);}
}
int main() {
 mcs96_device c;
 require(c.any_r8(0x6041)==0,"fresh disabled board default backing byte");
 for (unsigned latency : {0u,32u}) {
  c.board.configure(latency);
  require(c.any_r8(0x6041)==0,"configured receiver starts low");
  // Board-only TX API: no CPU instruction, no guest memory write.
  for (auto output : {0x01u,0x7Fu,0xFFu}) {
   c.board.write(100,0x6041,output);
   require(c.board.tx1==output,"TX latch records write");
   require(c.any_r8(0x6041)==0,"TX bit zero not asserted on RX");
  }
  // A stock-like wake on the first port must not also feed the second.
  c.board.write(120,0x6040,0x55);
  c.board.advance(15000);
  require(c.any_r8(0x6041)==0,"board timer/first port do not publish RX");
 }
 std::cout<<"PASS: default disabled, latency 0/32, TX latch and receiver independent, first-port activity keeps RX low\n";
}
