// Virtual 0261200404 bench: line commands on stdin.
#include <deque>
#include <cmath>
#include <cstring>
#include <functional>
#include <iostream>
#include <map>
#include <sstream>
#include "core404.inc"
using namespace std;
static vector<tuple<u64,u8,u16,u8>> txlog; static void sertap(u64 t,u16,u8 r,u8 v,u8 con,u16 baud,bool,u64){if(r==7)txlog.push_back({t,v,baud,con});}
struct VM{ mcs96_device c; double rpm=0,half=0,ne=0,pr=0; unsigned hs=1,ri=0; bool pd=false; function<void(mcs96_device&)> cb; deque<pair<u64,u8>> rx; struct Seg{u64 t;bool v;};deque<Seg> wave;bool wl=true;u64 fe=0,wend=0;bool ub=false;vector<Seg> past; /* линия по битам: приёмник сам выбирает точки отсчёта на своей скорости */
 bool lev(u64 t){bool v=true;for(auto&p:past){if(p.t>t)break;v=p.v;}for(auto&p:wave){if(p.t>t)break;v=p.v;}return v;}
 void line(){u64 now=c.cycles;while(!wave.empty()&&wave.front().t<=now){auto g=wave.front();wave.pop_front();past.push_back(g);if(past.size()>60)past.erase(past.begin(),past.begin()+20);
   if(wl&&!g.v&&!ub&&(c.con&8)){ub=true;fe=g.t;}wl=g.v;if(g.v){c.board.in0|=2;c.board.in1|=2;}else{c.board.in0&=~2;c.board.in1&=~2;}}
  if(ub){double T=double((c.baud&32767)+1)*64;unsigned m=c.con&3,nb=m==3?9:8;if(now>=fe+u64(T*(nb+1.5))){auto L=[&](double k){return lev(fe+u64(T*k));};unsigned b=0;for(int i=0;i<8;i++)b|=L(i+1.5)<<i;bool n9=m==3&&L(9.5);bool st=L(nb+1.5);ub=false;c.receive9(b,n9,!st);}}}
 bool ignoff=false,cam=true,crank=true; unsigned rst=0; vector<pair<u64,u16>> rstlog; u64 maxgap=0;
 u8 ios=0; array<u64,6> hi{},since{}; array<unsigned,6> edges{};
 array<unsigned,65536> cov{};u8 q0=0;bool fb=false,ews=true;u64 ewst=0;struct K{u64 t;double an;u8 ch,v;};vector<K> coil,hev;double angle(){return ((ri%2)*120+hs-1+(half>0?1-(ne-c.cycles)/half:0))*3;}
 void init(const char*f){ifstream i(f,ios::binary);vector<char>b((istreambuf_iterator<char>(i)),{});assert(b.size()==65536);memcpy(&c.mem[0x2000],&b[0x2000],0xE000);c.device_reset();c.echo=false;c.external_p23=1;c.serial_observer=sertap;
  uint16_t a[8]={200,560,100,800,512,512,360,512};for(int k=0;k<8;k++)c.analog[k]=a[k];
  cb=[this](mcs96_device&d){if(half<=0)return;double now=d.cycles;while(ne<=now||(pd&&pr<=now)){if(pd&&pr<=ne){d.external_p23=1;pd=false;continue;}if(hs<=116&&crank)d.hsi_pin(1,hs%2);if(cam&&hs==60)d.external_p23=ri%2;if(++hs>120){hs=1;ri++;}ne+=half;}};
  c.inject=[](mcs96_device&d,void*p){(*(function<void(mcs96_device&)>*)p)(d);};c.context=&cb;}
 void speed(double r){rpm=r;if(r<40){half=0;hs=1;ri=0;pd=false;c.external_p23=1;return;}double u=6e6/r,now=c.cycles;if(half<=0)ne=now+u;else if(ne>now)ne=now+(ne-now)*u/half;half=u;}
 void run(u64 n){u64 e=c.cycles+n;unsigned w=c.wd_resets;while(c.cycles<e){u16 pc=c.PC;c.mem[0x10]&=~0;step(c);if(c.inst_state!=0)cov[pc]++;
   if(c.PC==0x2080&&pc!=0x2080){rst++;rstlog.push_back({c.cycles,pc});}
   if(ews&&c.cycles>=ewst){ewst=c.cycles+60000;c.mem[0xe3]=(c.mem[0xe3]&~1)|16;} /* модуль EWS в модели не изображён: считаем, что он ответил верно; "ews 0" это отключает */
   c.board.advance(c.cycles);u8 q=c.mem[0x441];if(q!=q0){double an=((ri%2)*120+hs-1+(half>0?1-(ne-c.cycles)/half:0))*3;coil.push_back({c.cycles,an,u8(q^q0),q});q0=q;if(fb)c.pending_irq|=16;if(coil.size()>5000)coil.erase(coil.begin(),coil.begin()+2500);}u8 o=c.ios0&63;if(o!=ios){for(int k=0;k<6;k++)if((o^ios)>>k&1){hev.push_back({c.cycles,angle(),u8(k),u8(o>>k&1)});if(hev.size()>8000)hev.erase(hev.begin(),hev.begin()+4000);if(o>>k&1)since[k]=c.cycles;else hi[k]+=c.cycles-since[k];edges[k]++;}ios=o;}
   if(!wave.empty()||ub)line();
   if(!rx.empty()&&c.cycles>=rx.front().first){c.receive9(rx.front().second,false);rx.pop_front();}}(void)w;}
};
int main(int n,char**a){VM*v=new VM;v->init(a[1]);string l;cout<<hex;
 while(getline(cin,l)){istringstream s(l);string k;s>>k;auto&c=v->c;
  try{
  if(k=="run"){double ms;s>>dec>>ms;v->run(u64(ms*12000));cout<<"ok "<<dec<<v->rst<<" wd "<<c.wd_resets<<" t "<<c.cycles/12000<<hex<<" pc "<<c.PC<<"\n";}
  else if(k=="ews"){int x;s>>dec>>x;v->ews=x;cout<<"ok\n";}
  else if(k=="fb"){int x;s>>dec>>x;v->fb=x;cout<<"ok\n";} // подтверждение искры на входе HSI.0 (INT_PEND бит 4)
  else if(k=="rpm"){double r;s>>dec>>r;v->speed(r);cout<<"ok\n";}
  else if(k=="ramp"){double r,ms;s>>dec>>r>>ms;double r0=v->rpm;int N=max(1,int(ms/2));for(int i=1;i<=N;i++){v->speed(r0+(r-r0)*i/N);v->run(24000);}cout<<"ok\n";}
  else if(k=="adc"){int i,x;s>>dec>>i>>x;c.analog[i]=x;cout<<"ok\n";}
  else if(k=="in"){int i,x;s>>i>>hex>>x;(i==0?c.board.in0:i==1?c.board.in1:c.io480)=x;cout<<"ok\n";}
  else if(k=="p1"){int bit,x;s>>dec>>bit>>x;v->ignoff=false;cout<<"ok\n";}
  else if(k=="p2in"){int m;s>>hex>>m;c.p2low=m;cout<<"ok\n";}
  else if(k=="r"){int ad,nn;s>>hex>>ad>>nn;for(int i=0;i<nn;i++){char b[4];snprintf(b,4,"%02x",c.mem[ad+i]);cout<<b;}cout<<"\n";}
  else if(k=="w"){int ad,x;s>>hex>>ad;while(s>>x)c.mem[ad++]=x;cout<<"ok\n";}
  else if(k=="rst"){for(auto&e:v->rstlog)cout<<dec<<e.first/12000<<":"<<hex<<e.second<<" ";cout<<"\n";}
  else if(k=="hso"){for(int i=0;i<6;i++){cout<<dec<<v->edges[i]<<","<<v->hi[i]/12000.0<<" ";v->edges[i]=0;v->hi[i]=0;}cout<<hex<<"\n";}
  else if(k=="link"){int nn;s>>dec>>nn;auto&g=c.board.log;size_t b=g.size()>size_t(nn)?g.size()-nn:0;for(size_t i=b;i<g.size();i++){for(u8 x:g[i]){char q[4];snprintf(q,4,"%02x",x);cout<<q;}cout<<" ";}cout<<dec<<"frames "<<c.board.frames<<" ab "<<c.board.aborted<<" early "<<c.board.early<<hex<<"\n";}
  else if(k=="tx"){for(auto&e:txlog)cout<<dec<<get<0>(e)/12<<":"<<hex<<int(get<1>(e))<<":"<<get<2>(e)<<":"<<int(get<3>(e))<<" ";txlog.clear();cout<<"\n";}
  else if(k=="rx"){double gap;string h;s>>dec>>gap>>h;u64 t=v->rx.empty()?c.cycles:v->rx.back().first;for(size_t i=0;i<h.size();i+=2){t+=u64(gap*12);v->rx.push_back({t,u8(stoi(h.substr(i,2),nullptr,16))});}cout<<"ok\n";}
  else if(k=="rxb"){double bit;string par,h;s>>dec>>bit>>par>>h;u64 B=u64(bit*12),t=max<u64>(c.cycles,v->wend);for(size_t i=0;i<h.size();i+=2){int x=stoi(h.substr(i,2),nullptr,16),q=0;v->wave.push_back({t,false});t+=B;for(int j=0;j<8;j++){v->wave.push_back({t,bool(x>>j&1)});q^=x>>j&1;t+=B;}if(par=="e"){v->wave.push_back({t,bool(q)});t+=B;}v->wave.push_back({t,true});t+=B;}v->wend=t;cout<<"ok\n";}
  else if(k=="ram"){for(int i=0x100;i<0x2000;i++)if(c.rd[i]||c.wr[i])cout<<hex<<i<<":"<<(c.rd[i]?"r":"")<<(c.wr[i]?"w":"")<<":"<<c.lastw[i]<<" ";cout<<"\n";}
  else if(k=="ramclr"){c.rd.fill(0);c.wr.fill(0);cout<<"ok\n";}
  else if(k=="cov"){for(int i=0;i<65536;i++)if(v->cov[i])cout<<i<<" ";cout<<"\n";}
  else if(k=="echo"){int x;s>>x;c.echo=x;cout<<"ok\n";}
  else if(k=="crank"){int x;s>>x;v->crank=x;cout<<"ok\n";} else if(k=="cam"){int x;s>>x;v->cam=x;cout<<"ok\n";}
  else if(k=="reset"){c.device_reset();cout<<"ok\n";}
  else if(k=="coil"){int nn;s>>dec>>nn;size_t b=v->coil.size()>size_t(nn)?v->coil.size()-nn:0;for(size_t i=b;i<v->coil.size();i++)cout<<dec<<v->coil[i].t/12<<":"<<v->coil[i].an<<":"<<int(v->coil[i].ch)<<":"<<int(v->coil[i].v)<<" ";cout<<"\n";}
  else if(k=="hev"){int ch,nn;s>>dec>>ch>>nn;vector<VM::K> q;for(auto&e:v->hev)if(e.ch==ch)q.push_back(e);size_t b=q.size()>size_t(nn)?q.size()-nn:0;for(size_t i=b;i<q.size();i++)cout<<dec<<q[i].t/12<<":"<<q[i].an<<":"<<int(q[i].v)<<" ";cout<<"\n";}
  else if(k=="rom"){for(int i=0;i<0x3000;i++)if(c.rom[i])cout<<hex<<i+0xC000<<":"<<dec<<c.rom[i]<<" ";cout<<"\n";}
  else if(k=="romclr"){c.rom.fill(0);cout<<"ok\n";}
  else if(k=="bye")break; else cout<<"?\n";
  }catch(exception&e){cout<<"EXC "<<e.what()<<" pc "<<c.PPC<<"\n";}
  cout.flush();}
}
