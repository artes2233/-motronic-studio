#include "core58.inc"
#include <iostream>
#include <vector>
struct E{unsigned pc,addr,data,con,baud;};
std::vector<E> se;
static void observe(u64,u16 pc,u8 a,u8 d,u8 c,u16 b,bool,u64){se.push_back({pc,a,d,c,b});}
int main(int argc,char**argv){
 assert(argc==3);mcs96_device c;std::ifstream rom(argv[1],std::ios::binary),mask(argv[2],std::ios::binary);
 rom.read((char*)c.mem.data()+0x8000,32768);mask.read((char*)c.mem.data()+0x2000,8192);
 assert(rom.gcount()==32768&&mask.gcount()==8192);
 c.serial_observer=observe;
 std::cout<<"path,old_c7,old_baud,new_baud,new_con,new_c7,old4304,new4304,overlay,ext_changes,steps\n";
 unsigned sum=0,steps=0;
 for(unsigned path=0;path<3;path++)for(unsigned flags=0;flags<256;flags++)for(unsigned seed:{0u,255u}){
  c.cycles=0;c.device_reset();c.PC=(path==0?0x22a9:path==1?0x22c9:0x26a6);
  c.baud=(flags*257)^0x5a23;c.con=seed?0x1b:0x11;c.high=false;se.clear();auto oldbaud=c.baud;
  c.reg_w16(0x18,0x5f00);c.any_w16(0x5f00,0x7777);c.reg_w8(0x26,c.mem[0x8070]);
  c.mem[0xc7]=flags;c.mem[0xc6]=flags^0xff;c.mem[0xb9]=255;c.mem[0xe1]=0xf3;c.mem[0xe2]=0xf4;
  for(unsigned a=0x4000;a<0x5000;a++)c.mem[a]=(seed+flags+a*31)&255;
  auto before=c.mem;
  unsigned stop=path==2?0x26b0:0x7777,n=0;
  for(;c.PC!=stop&&n<200;n++)step(c);
  assert(c.PC==stop&&c.high==false);
  auto expbaud=path==1?0x8013u:0x8000u;
  assert(c.baud==expbaud&&c.con==0x1b);
  unsigned f=path==1?(flags&0xbd):((flags&0xfe)|0x40);
  assert(c.mem[0xc7]==f);
  assert(c.mem[0xc6]==(path==1?(flags^0xff):((flags^0xff)&0x80)));
  assert(c.mem[0xb9]==(path==1?255:251));
  assert(se.size()==3);
  bool open=path==1;
  assert(se[0].pc==(open?0x22cf:0x22ab)&&se[0].addr==14&&se[0].data==(open?0x13:0));
  assert(se[1].pc==(open?0x22d4:0x22b0)&&se[1].addr==14&&se[1].data==0x80);
  assert(se[2].pc==(open?0x22d9:0x22b5)&&se[2].addr==17&&se[2].data==0x1b);
  for(unsigned a=0x4000;a<0x5000;a++){
   auto expected=before[a];
   if(a==0x46b8)expected=0;
   if(open){
    if(a==0x4672||a==0x4673||a==0x46b7)expected=0;
    if(a==0x46b4)expected=0x14;
   }else{
    if(a>=0x4303&&a<=0x430e)expected=a==0x4303?0x1e:a<=0x4306?0x80:0;
    if(a>=0x4508&&a<=0x4517){
     const u8 table[]={0x72,0x44,0x73,0x44,0x8e,0x00,0xd4,0x00,0xd0,0x00,0xca,0x00,0xd2,0x00,0xb6,0x00};
     expected=table[a-0x4508];
    }
   }
   if(c.mem[a]!=expected){std::cerr<<"mem diff "<<std::hex<<a<<" "<<unsigned(c.mem[a])<<" "<<unsigned(expected)<<" path "<<path<<" flags "<<flags<<"\n";return 3;}
  }
  assert(c.mem[0xe2]==(open?0:0xf4)&&c.mem[0xe1]==(open?3:0xf3));
  sum++;steps+=n;
  if(flags%17==0&&seed==0){
   std::cout<<path<<','<<flags<<','<<oldbaud<<','<<c.baud<<','<<unsigned(c.con)<<','<<unsigned(c.mem[0xc7])<<','<<unsigned(before[0x4304])<<','<<unsigned(c.mem[0x4304])<<',';
   for(unsigned a=0x4303;a<=0x430e;a++)printf("%02x",c.mem[a]);
   std::cout<<',';
   for(unsigned a=0x4000;a<0x5000;a++)if(before[a]!=c.mem[a])printf("%04x ",a);
   std::cout<<','<<n<<'\n';
  }
 }
 std::cerr<<"cases="<<sum<<" instructions="<<steps<<'\n';
}
