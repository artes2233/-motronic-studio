#include "core58.inc"
#include <iostream>
#include <algorithm>
#include <stdexcept>

struct Test {
    mcs96_device base;
    unsigned total=0, errors=0;
    Test(char* rom,char* mask) {
        load(rom,0x8000,32768); load(mask,0x2000,8192);
        base.device_reset(); base.PSW=0;
        base.reg_w16(0x68,0xea00);base.reg_w16(0x6a,0xeafe);
        base.reg_w16(0x6c,0xebfa);base.reg_w16(0x6e,0xf8ce);
        base.reg_w16(0x18,0x5f00);
    }
    void load(char* path,int addr,int size){
        std::ifstream f(path,std::ios::binary);f.read((char*)base.mem.data()+addr,size);
        if(f.gcount()!=size)throw std::runtime_error("short ROM");
    }
    void check(bool ok){++total;errors+=!ok;}
    void result(const char* suite){
        std::cout<<suite<<","<<total<<","<<errors<<"\n";
        if(errors)throw std::runtime_error(suite);
        total=errors=0;
    }
};
void exec(mcs96_device& c,int start,int stop){
    c.PC=start;c.inst_state=c.STATE_FETCH;
    for(int i=0;i<500 && c.PC!=stop;i++)step(c);
    if(c.PC!=stop)throw std::runtime_error("stop PC");
}
struct Axis{int i,j,f,d;};
Axis axis(const u8* p,int x){
    int n=p[1],v=256;for(int i=0;i<n;i++)v-=p[i+2];
    if(x<=v)return {0,0,0,1};
    for(int i=0;i<n-1;i++){int d=p[i+2];if(x<v+d)return {i,i+1,x-v,d};v+=d;}
    return {n-1,n-1,0,1};
}
int interpolate(int a,int b,Axis t){return a+(b-a)*t.f/t.d;}
int factor(mcs96_device& c,int mode,int cd,int d2){
    const u8* p=&c.mem[mode&2?0xf0bb:mode&1?0xf0da:0xf0fc];
    auto row=axis(p,cd);auto q=p+2+p[1];
    if((mode&3)==1)return interpolate(q[row.i]*256,q[row.j]*256,row);
    auto col=axis(q,d2);auto body=q+2+q[1];
    auto value=[&](int i){return interpolate(body[i*q[1]+col.i]*256,body[i*q[1]+col.j]*256,col);};
    return interpolate(value(row.i),value(row.j),row);
}
int main(int argc,char**argv){
    if(argc!=3)return 2;
    Test t(argv[1],argv[2]);std::cout<<"suite,cases,errors\n";
    for(int v:{0,1,30,127,128,254,255}){
        auto c=t.base;c.mem[0xea6b]=v;exec(c,0x8821,0x8847);
        t.check(c.mem[0xd2]==v&&c.mem[0xd3]==v&&c.any_r16(0x44ce)==u16(v*50)&&c.any_r16(0x44d0)==c.any_r16(0x44ce));
        c.mem[0xb6]=4;c.mem[0x4661]=137;exec(c,0xe24a,0xe26f);
        t.check(c.any_r16(0x44d0)==v*50&&c.any_r16(0x44ce)==v*50&&c.mem[0x4661]==0);
    }
    t.result("startup_and_B6_bit2");
    for(int old:{0,1,49,12799,32768,65535})for(int target:{0,1,50,12800,32767,65535})
    for(int w:{0,1,127,128,254,255})for(int r:{0,1,127,254,255})
    for(int cc:{99,100,101})for(int mode:{0,1,2,255}){
        auto c=t.base;c.any_w16(0x44ce,old);c.reg_w16(0x40,target);
        c.mem[0x4662]=w;c.mem[0x4661]=r;c.mem[0xea61]=100;c.mem[0xcc]=cc;c.mem[0x4490]=mode;
        exec(c,0xe294,0xe2ed);
        int fixed=(target>=old&&cc>100&&mode>1)?256*target:256*old+r+(target-old)*w;
        t.check(c.any_r16(0x44ce)==fixed/256 && c.mem[0x4661]==fixed%256);
    }
    t.result("filter");
    for(int gate:{0,1})for(int v=0;v<=65535;v++){
        auto c=t.base;c.any_w16(0x44ce,v);c.any_w16(0x44d0,65535-v);c.mem[0xba]=gate*16;c.mem[0xd2]=73;c.mem[0xd3]=91;
        exec(c,0xbeab,gate?0xbec7:0xbef6);
        t.check(c.mem[0xd2]==(gate?(v/50)&255:73) && c.mem[0xd3]==(gate?((65535-v)/50)&255:91));
    }
    t.result("BA4_division");
    for(int mode=0;mode<4;mode++)for(int cd:{0,1,33,64,127,254,255})for(int d2:{0,1,15,30,100,127,254,255})for(int m:{0,1,32768,65535}){
        auto c=t.base;c.mem[0xb6]=mode;c.mem[0xcd]=cd;c.mem[0xd2]=d2;c.reg_w16(0x1e,m);
        int expected=factor(c,mode,cd,d2);
        exec(c,0x9a40,0x9a52);int descriptor=c.reg_r16(0x1a);exec(c,0x9a52,0x9a59);
        unsigned product=c.reg_r16(0x1c)|(unsigned(c.reg_r16(0x1e))<<16);
        t.check(descriptor==(mode&2?0x8224:mode&1?0x8226:0x8228)&&c.reg_r16(0x48)==expected&&product==unsigned(m)*expected);
    }
    t.result("map_and_product");
}
