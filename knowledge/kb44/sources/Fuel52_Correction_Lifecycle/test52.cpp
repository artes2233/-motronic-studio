#include "core58.inc"
#include <iostream>
#include <map>
static std::vector<u8> read(const char* p,size_t size){std::vector<u8>b(size);std::ifstream f(p,std::ios::binary);f.read((char*)b.data(),size);assert(f.gcount()==(long)size&&f.peek()==EOF);return b;}
int main(int argc,char**argv){assert(argc==3);auto b=read(argv[1],32768),m=read(argv[2],8192);mcs96_device c;std::copy(b.begin(),b.end(),c.mem.begin()+0x8000);std::copy(m.begin(),m.end(),c.mem.begin()+0x2000);unsigned long long n=0,steps=0,activated=0,high=0,low=0,switched=0;std::map<unsigned,unsigned long long> cov;
auto start=[&](int pc){c.PC=pc;c.PSW=0;c.pending_irq=c.pending1=0;c.irq_requested=false;c.inst_state=0x200;c.reg_w16(0x68,0xea00);};
auto run=[&](unsigned end){unsigned k=0;while(c.PC!=end&&k<100){cov[c.PC]++;step(c);k++;}steps+=k;if(c.PC!=end){fprintf(stderr,"unexpected PC %04x\n",c.PC);exit(1);}};
auto r=[&](unsigned a,unsigned v){if(c.reg_r8(a)!=v){fprintf(stderr,"FAIL n=%llu reg=%02x got=%u want=%u\n",n,a,c.reg_r8(a),v);exit(1);}};
unsigned t63=c.mem[0xea63],t64=c.mem[0xea64];
for(unsigned c5:{0u,2u,255u})for(unsigned b7:{0u,16u,255u})for(unsigned b8:{0u,1u,2u,255u})for(unsigned b6:{0u,2u})for(unsigned cf:{0u,t64,t64+1,255u})for(unsigned cb:{0u,80u,80+t63,81+t63,255u})for(unsigned da:{0u,1u,255u})for(unsigned db:{0u,1u,255u})for(unsigned ac:{3u,4u,5u})for(unsigned idx:{0u,5u}){
 start(0xc4aa);c.reg_w8(0xc5,c5);c.reg_w8(0xb7,b7);c.reg_w8(0xb8,b8);c.reg_w8(0xb6,b6);c.reg_w8(0xcf,cf);c.reg_w8(0xcb,cb);c.any_w8(0x46d8,80);c.any_w8(0x46da,da);c.any_w8(0x46db,db);c.reg_w8(0xac,ac);c.reg_w8(0xb4,99);c.reg_w8(0xaf,200);c.reg_w8(0xb9,0x25);c.reg_w8(0xd6,77);c.reg_w8(0xb5,88);c.reg_w16(0x8e,idx);
 unsigned eb8=b8,eb7=b7,ec5=c5,ed6=77,eb5=88,eb9=0x25,eac=ac,eb4=99,eaf=200;
 if(c5&2){activated++;eb8=(b8&254)|2;eb7|=16;ec5&=253;ed6=255;eb5=(idx+1)%6;if(b6&2)eb9|=128;}
 else if(cf>t64|| (cb>80?cb-80:0)>t63){high++;eb8|=1;if(b7&16){if(db){eac=5;eb4=c.mem[0xea12];eaf=(200+db)&255;}eb7&=239;}else if(ac==4){eac=5;switched++;}}
 else{low++;if(b7&16){if(da){eac=4;eb4=c.mem[0xea10];eaf=(200+da)&255;}eb7&=239;}}
 run(0xc52b);r(0xb8,eb8);r(0xb7,eb7);r(0xc5,ec5);r(0xd6,ed6);r(0xb5,eb5);r(0xb9,eb9);r(0xac,eac);r(0xb4,eb4);r(0xaf,eaf);n++;
}
printf("C4AA PASS %llu instructions=%llu activated=%llu high=%llu low=%llu mode4to5=%llu\n",n,steps,activated,high,low,switched);
auto old=n;auto oldsteps=steps;unsigned long long wrap=0,inc=0;
for(unsigned d=0;d<256;d++)for(unsigned i=0;i<6;i++)for(unsigned slot=0;slot<6;slot++){
 start(0xe1e6);c.reg_w16(0x8e,i);c.reg_w8(0xb5,slot);c.reg_w8(0xd6,d);unsigned next=(i+1)%6,ed=d;if(d!=254&&slot==next){ed=(d+1)&255;inc++;if(d==255)wrap++;}run(0xe1fc);r(0xd6,ed);if(c.reg_r16(0x8e)!=next)return 2;n++;
}printf("E1E6 PASS %llu instructions=%llu increments=%llu FF_to_00=%llu\n",n-old,steps-oldsteps,inc,wrap);
// Upstream request latch, isolated entry at 9DA2 (not whole 9D65 path).
old=n;oldsteps=steps;unsigned long long requested=0;
for(unsigned b7=0;b7<256;b7++)for(unsigned d8:{0u,1u,255u})for(unsigned c5:{0u,2u,0xfdu,255u})for(unsigned c0:{0u,16u,255u}){
 start(0x9da2);c.reg_w8(0xb7,b7);c.reg_w8(0xd8,d8);c.reg_w8(0xc5,c5);c.reg_w8(0xc0,c0);bool set=(b7&8)&&d8==0;requested+=set;run(0x9db0);r(0xc0,c0&239);r(0xc5,c5|(set?2:0));n++;
}printf("9DA2 PASS %llu instructions=%llu requests=%llu\n",n-old,steps-oldsteps,requested);
// Controlled fragment composition, not continuous full-engine execution.
unsigned long long life=0;auto life0=steps;
for(unsigned mode=0;mode<2;mode++)for(unsigned slot=0;slot<6;slot++){
 start(0xc4aa);c.reg_w8(0xc5,2);c.reg_w8(0xb7,0);c.reg_w8(0xb8,0);c.reg_w8(0xb6,0);c.reg_w16(0x8e,slot);c.reg_w8(0xac,4);run(0xc52b);
 if(mode){start(0xc4aa);c.reg_w8(0xcf,t64+1);c.reg_w8(0xac,4);c.any_w8(0x46db,1);run(0xc52b);}
 assert((c.reg_r8(0xb8)&3)==(2|mode));unsigned threshold=c.mem[mode?0xea65:0xea66],stop=std::max(16u,threshold),cleared=0;
 for(unsigned tick=1;tick<=6*(stop+1);tick++){
 start(0xe1e6);run(0xe1fc);unsigned d=c.reg_r8(0xd6),i=c.reg_r16(0x8e);if(tick==1){assert(d==0);assert(i==(slot+1)%6);}
 unsigned prev=c.reg_r8(0xb8),ac=c.reg_r8(0xac),b4=c.reg_r8(0xb4);unsigned expect=1000;
 if((prev&2)&&d<=15)expect=1000u*c.mem[(mode?0xee7c:0xee6c)+d]/64;
 if((prev&2)&&d>=threshold){if(ac==4||ac==5){ac=0x83;b4=1;}if(d>15)prev&=~2;}
 start(0xe42a);c.reg_w16(0x6c,0xebfa);c.reg_w16(0x42,1000);c.any_w8(0x4645,0x83);run(0xe49c);assert(c.reg_r16(0x42)==expect);r(0xb8,prev);r(0xac,ac);r(0xb4,b4);life++;
 if(tick%6==1)printf("life,%u,%u,%u,%u,%u,%u,%u,%u\n",mode,slot,tick,d,c.reg_r8(0xb5),i,expect,prev);
 if(!(prev&2)){assert(d==stop);cleared=tick;break;}}
 assert(cleared==6*stop+1);printf("clear,mode=%u,slot=%u,d=%u,tick=%u\n",mode,slot,stop,cleared);
}printf("Lifecycle PASS %llu instructions=%llu\n",life,steps-life0);
for(auto [pc,count]:cov)fprintf(stderr,"%04x %llu\n",pc,count);
}
