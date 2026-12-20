#define main worker_main
#include "source/bench_watch.cpp"
#undef main
int main(){
 configure_watch(0,2,"457C",2);ramlog.open("cap.bin");
 record_ram(0,0,0x1234,0x457d,0x457d,1,2,-1,0,0,0); // ignored
 for(unsigned i=0;i<174762;i++)record_ram(0,0,0x1234,0x457c,0x457c,1,2,-1,0,0,0);
 bool rejected=false;try{record_ram(0,0,0x1234,0x457c,0x457c,1,2,-1,0,0,0);}catch(const exception&){rejected=true;}
 if(!rejected||watch.count!=174762||bounded::total!=4194288) return 1;
 ramlog.clear();ramlog.finish();if(fs::file_size("cap.bin")!=4194288)return 2;
 cout<<"PASS record cap: 174762 records / 4194288 bytes, next record rejected before write\n";
}
