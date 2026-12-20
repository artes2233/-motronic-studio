#include "core58.inc"
std::vector<std::pair<u64,u8>> tx; void obs(u64 cy,u16 pc,u16 a,u8 v,bool wr){if(wr&&a==0x6040)tx.push_back({cy,v});}
int main(int argc,char**argv){std::array<u8,32768>b{};std::ifstream f(argv[1],std::ios::binary);f.read((char*)b.data(),b.size());assert(f.gcount()==b.size());unsigned n=0;u64 minwait=~0ull,maxwait=0;
for(unsigned side:{0,1})for(unsigned w:{0,1,255,256,257,500,3000,32768,65535})for(unsigned b87:{0,1})for(unsigned p16:{0,1})for(unsigned prev:{0,65530}){
 mcs96_device c;std::copy(b.begin(),b.end(),c.mem.begin()+0x8000);c.device_reset();c.PC=side?0xe600:0xe4e2;c.any_w16(0x44d8,w);c.any_w16(0x4564,prev);c.reg_w8(0xb8,b87?128:0);c.mem[15]=p16?64:0;c.observer=obs;tx.clear();
 unsigned stop=side?0xe631:0xe518;run(c,stop,2000);bool send=!b87&&p16==side;
 if(send){unsigned v=side?(w>>8):(w&255);assert(tx.size()==2&&tx[0].second==v&&tx[1].second==v&&!bool(c.reg_r8(0xb8)&128));minwait=std::min(minwait,tx[0].first);maxwait=std::max(maxwait,tx[0].first);}
 else {assert(tx.empty()&&(c.reg_r8(0xb8)&128)&&c.any_r16(0x4564)==prev);}
 n++;
}
printf("E4E2..E518/E600..E631 %u PASS on %s. Tx exactly low-low/high-high on respective sides; B8.7 blocks and wrong P1.6 times out, first Tx model cycles range %llu..%llu.\n",n,argv[1],(unsigned long long)minwait,(unsigned long long)maxwait);
}
