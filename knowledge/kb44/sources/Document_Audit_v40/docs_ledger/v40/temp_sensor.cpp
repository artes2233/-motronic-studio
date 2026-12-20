#include "core58.inc"
#include <iostream>
struct Axis{int i,f,d;};
static Axis locate(const u8*p,int x){int n=p[1],lo=256;for(int i=0;i<n;i++)lo-=p[2+i];if(x<=lo)return{0,0,1};for(int i=0;i<n-1;i++){int d=p[2+i];if(x<lo+d)return{i,x-lo,d};lo+=d;}return{n-1,0,1};}
static int expected(const u8*p,int x){auto a=locate(p,x);auto v=p+2+p[1];int y0=256*v[a.i],y1=256*v[std::min(a.i+1,p[1]-1)];return y0+(y1-y0)*a.f/a.d;}
int main(int argc,char**argv){
 assert(argc==3);mcs96_device c;std::ifstream rom(argv[1],std::ios::binary),mask(argv[2],std::ios::binary);
 rom.read((char*)c.mem.data()+0x8000,32768);mask.read((char*)c.mem.data()+0x2000,8192);assert(rom.gcount()==32768&&mask.gcount()==8192);
 auto table=c.mem.data()+0xeefc;assert(table[0]==0x27&&table[1]==15);
 assert(c.any_r16(0x81e4)==2&&c.any_r16(0x81e6)==2&&c.any_r16(0xf8d0)==0xeefc);
 std::cout<<"kind,adc_iat,adc_ect,old_flags,old_iat,old_ect,expected_qiat,expected_qect,map_qiat,map_qect,out_iat,out_ect,new_flags,pcs,steps\n";
 auto test=[&](bool startup,unsigned x,unsigned y,unsigned flags,unsigned oldI,unsigned oldE){
  c.cycles=0;c.device_reset();c.reg_w16(0x18,0x5f00);c.reg_w16(0x68,0xea00);c.reg_w16(0x6a,0xeafe);c.reg_w16(0x6c,0xebfa);c.reg_w16(0x6e,0xf8ce);
  c.reg_w16(0x1a,0x81e4);c.reg_w8(0xb6,0);c.reg_w8(0xb7,0);c.reg_w8(0xbd,0);c.reg_w8(0xcd,20);
  c.mem[0x4005]=0xff;c.mem[0x463c]=x;c.mem[0x463d]=y;c.reg_w8(0x26,flags);c.reg_w8(0xd0,oldI);c.reg_w8(0xd4,oldE);
  c.PC=startup?0x8c74:0x90df;u16 stop=startup?0x8c8e:0x91b2;
  std::string pcs;unsigned qx=65536,qy=65536,n=0;
  for(;c.PC!=stop&&n<1000;n++){
   u16 pc=c.PC;
   if(pc>=0x90df&&pc<0x91b2){char b[12];snprintf(b,sizeof(b),"%04x ",pc);pcs+=b;}
   if(pc==(startup?0x8c80:0x90e7))qx=c.reg_r16(0x48);
   if(pc==(startup?0x8c8b:0x9146))qy=c.reg_r16(0x48);
   step(c);
  }
  if(c.PC!=stop){std::cerr<<"PC "<<std::hex<<c.PC<<" x "<<x<<" y "<<y<<"\n";return false;}
  unsigned ex=expected(table,x),ey=expected(table,y);
  if(qx!=ex||qy!=ey){std::cerr<<"q unexpected "<<x<<" "<<y<<" "<<qx<<" "<<qy<<" "<<ex<<" "<<ey<<" pc "<<std::hex<<c.PC<<"\n";return false;}
  unsigned a=c.reg_r8(0xd0),b=c.reg_r8(0xd4);
  if(startup&&(a!=(ex>>8)||b!=(ey>>8))){std::cerr<<"startup mismatch\n";return false;}
  std::cout<<startup<<','<<x<<','<<y<<','<<flags<<','<<oldI<<','<<oldE<<','<<ex<<','<<ey<<','<<qx<<','<<qy<<','<<a<<','<<b<<','<<unsigned(c.mem[0x4005])<<','<<pcs<<','<<n<<'\n';return true;
 };
 for(unsigned x=0;x<256;x++) if(!test(true,x,(x*53+17)&255,0,17,205))return 2;
 for(unsigned f=0;f<256;f++)if(!(f&0x1c))for(unsigned x=0;x<256;x++)
  if(!test(false,x,(x*53+17)&255,f,17,205))return 3;
 for(unsigned f=0;f<256;f++)if(!(f&0x1c))for(unsigned x:{0u,15u,16u,17u,249u,250u,251u,252u,255u})for(unsigned y:{0u,15u,16u,17u,249u,250u,251u,252u,255u}) if(y!=((x*53+17)&255)&&!test(false,x,y,f,17,205))return 4;
}
