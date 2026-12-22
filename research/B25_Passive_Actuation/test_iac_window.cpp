#include "iac_window.h"
using namespace iac_trace;
constexpr bool channels(){
 Window w;w.begin(100,8);w.observe(102,8,12,CAM);w.observe(105,12,4,DIRECT);
 w.observe(107,4,8,CAM);w.observe(109,8,0,CAM);
 if(!w.finish(112,0)||w.channels[0].high!=5||w.channels[1].high!=7)return false;
 auto a=w.channels[0];auto b=w.channels[1];
 if(a.initial||!b.initial||a.final||b.final||
    a.rises[CAM]!=1||a.falls[CAM]!=1||a.rises[DIRECT]||a.falls[DIRECT]||
    b.rises[CAM]!=1||b.falls[CAM]!=1||b.rises[DIRECT]||b.falls[DIRECT]!=1)return false;
 w.begin(112,4);if(!w.finish(120,4)||w.channels[0].high!=8||w.channels[1].high!=0||w.channels[0].rises[CAM])return false;
 w.begin(120,0);w.observe(130,0,4,CAM);
 return w.finish(130,4)&&w.channels[0].high==0&&w.channels[0].final;
}
constexpr bool rejects(){
 Window w;w.begin(10,0);w.observe(11,0,0,RESET);if(w.finish(12,0))return false;
 w.begin(10,0);w.observe(11,4,0,CAM);if(w.finish(12,0))return false;
 w.begin(10,0);w.observe(9,0,4,CAM);if(w.finish(12,4))return false;
 w.begin(10,0);w.observe(14,0,4,CAM);if(w.finish(12,4))return false;
 w.begin(10,0);if(w.finish(10,0))return false;
 w.begin(10,0);if(w.finish(14,4))return false;
 w.begin(10,0);return w.finish(11,0)&&!w.finish(12,0);
}
static_assert(channels());
static_assert(rejects());
int main(){}
