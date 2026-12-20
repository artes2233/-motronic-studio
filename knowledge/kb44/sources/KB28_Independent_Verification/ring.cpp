#include <array>
#include <atomic>
#include <cassert>
#include <cstdint>
#include <cstdio>
#include <thread>
using U=uint32_t;
struct Ev{U seq,t;uint16_t a;uint8_t v;};
struct Ring{static constexpr U N=64;std::array<Ev,N> q{};std::atomic<U> head{0},tail{0},fault{1};U seq=0;
 void trip(U why){fault.fetch_or(why,std::memory_order_release);}
 void restart(bool attested){head=0;tail=0;seq=0;fault.store(attested?0:1,std::memory_order_release);}
 bool push(U t,uint16_t a,uint8_t v,bool qualified=true){if(fault.load(std::memory_order_acquire))return false;if(!qualified||a<0x4000||a>=0x6000){trip(2);return false;}U h=head.load(std::memory_order_relaxed);if(h>=UINT32_MAX-N){trip(16);return false;}if(h-tail.load(std::memory_order_acquire)>=N){trip(4);return false;}q[h%N]={++seq,t,a,v};head.store(h+1,std::memory_order_release);return true;}
 bool take(Ev&e){U t=tail.load(std::memory_order_relaxed);if(t==head.load(std::memory_order_acquire))return false;e=q[t%N];tail.store(t+1,std::memory_order_release);return true;}
};
struct Cell{U at=0;uint8_t value=0;bool known=false;};
struct Cache{Ring&r;std::array<Cell,8192> c{};U expected=1,time=0,epoch=0,nonce=0,issue=0;uint16_t target=0;bool pending=false;
 void restart(bool attested){++epoch;assert(epoch);r.restart(attested);expected=1;time=0;nonce=0;pending=false;c={};}
 static bool eligible(uint16_t a){return a>=0x4000&&a<0x6000&&(a<0x4672||a>=0x46b9);}
 bool pump(){Ev e;while(!r.fault.load(std::memory_order_acquire)&&r.take(e)){if(e.seq!=expected++||e.t<time){r.trip(8);break;}time=e.t;if(eligible(e.a))c[e.a-0x4000]={e.t,e.v,true};}if(r.fault.load(std::memory_order_acquire)){pending=false;c={};return false;}return true;}
 bool get(uint16_t a,uint8_t&v){if(!eligible(a)||!pump())return false;auto x=c[a-0x4000];if(!x.known||r.fault.load(std::memory_order_acquire))return false;v=x.value;return true;}
 struct Ticket{U epoch=0,nonce=0;};
 Ticket request(uint16_t a,U t){if(!eligible(a)||!pump()||pending||t<time)return {};if(nonce==UINT32_MAX){r.trip(16);return {};}pending=true;target=a;issue=t;return {epoch,++nonce};}
 bool seed(Ticket x,uint8_t v){if(!pump()||!pending||x.epoch!=epoch||x.nonce!=nonce)return false;auto&cell=c[target-0x4000];if(!cell.known||cell.at<issue)cell={issue,v,true};pending=false;return !r.fault.load(std::memory_order_acquire);}
 // Caller must establish producer quiescence or a synchronized, external watermark.
 bool finish(U last){if(!pump())return false;if(expected-1!=last){r.trip(64);return pump();}return true;}
};
int main(){Ring r;Cache c{r};uint8_t v;uint64_t burst=0,drop=0,tail=0,concurrent=0;
 for(U b=1;b<=64;b++){c.restart(true);for(U k=0;k<96;k++){for(U i=0;i<b;i++)assert(r.push(k*b+i,0x4000+i,uint8_t(k+i)));assert(c.pump());for(U i=0;i<b;i++){assert(c.get(0x4000+i,v)&&v==uint8_t(k+i));burst++;}}}
 c.restart(false);assert(!c.get(0x4000,v));c.restart(true);for(U i=0;i<64;i++)assert(r.push(i,0x4000,i));assert(!r.push(64,0x4000,0)&&!c.get(0x4000,v));
 for(U d=0;d<63;d++){c.restart(true);for(U i=0;i<64;i++)assert(r.push(i,0x4000,i));for(U i=d;i<63;i++)r.q[i]=r.q[i+1];r.head.store(63);assert(!c.get(0x4000,v));drop++;}
 // A final dropped numbered event lacks a following gap. An external attested
 // watermark catches that particular loss at quiescence, but cannot detect
 // a loss before numbering. The negative control intentionally omits watermark.
 for(U k=1;k<=64;k++){c.restart(true);for(U i=0;i<k;i++)assert(r.push(i,0x4000,i));r.head.store(k-1);bool visible=c.get(0x4000,v);assert(visible==(k>1));assert(!c.finish(k));assert(!c.get(0x4000,v));tail++;}
 c.restart(true);auto t=c.request(0x4000,7);assert(r.push(8,0x4000,0x62)&&c.seed(t,0x42)&&c.get(0x4000,v)&&v==0x62);auto old=c.request(0x4000,9);r.trip(32);assert(!c.get(0x4000,v));c.restart(true);assert(!c.seed(old,0));assert(r.push(10,0x4000,1)&&r.push(8,0x4000,2)&&!c.get(0x4000,v));c.restart(true);assert(!r.push(0,0x4000,0,false)&&!c.get(0x4000,v));
 // 71 diagnostic exclusions remain unknown even if written.
 c.restart(true);for(U a=0x4672;a<0x46b9;a++){assert(r.push(a,a,0x42));assert(c.pump());assert(!c.get(a,v));}
 // SPSC threads; globally sequential timestamps and source ownership. Restart only quiescent.
 for(U round=0;round<20;round++){c.restart(true);std::atomic<bool> done{false};std::thread p([&]{for(U i=0;i<100000;i++){while(r.head.load()-r.tail.load()>=32)std::this_thread::yield();assert(r.push(i,0x4000,uint8_t(i)));}done.store(true,std::memory_order_release);});while(!done.load(std::memory_order_acquire)){assert(c.pump());std::this_thread::yield();}p.join();assert(c.get(0x4000,v)&&v==uint8_t(99999)&&c.expected==100001);assert(c.finish(100000));concurrent+=100000;}
 printf("burst_values=%llu interior_drops=%llu final_drops=%llu concurrent_events=%llu errors=0 host_atomic_U_lockfree=%d\n",(unsigned long long)burst,(unsigned long long)drop,(unsigned long long)tail,(unsigned long long)concurrent,r.head.is_lock_free());
}
