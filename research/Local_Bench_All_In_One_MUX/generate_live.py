#!/usr/bin/env python3
from pathlib import Path
import sys
base=Path(sys.argv[1]);out=Path(sys.argv[2]);s=base.read_text()
def edit(a,b):
 global s
 if s.count(a)!=1:raise ValueError(a)
 s=s.replace(a,b)
edit('static ofstream adc_out,write_out;',r'''static ofstream adc_out,write_out,step_out;
struct AdcEvent {unsigned id=0,ch=0,raw=0;u64 req=0,at=0,applied=0;bool sampled=false;};
struct InteractiveADC {
 vector<AdcEvent> q;array<AdcEvent,8> active{};
 array<u64,8> seen_cycle{};array<unsigned,8> seen_raw{};array<bool,8> seen{};
 unsigned accepted=0,applied=0,sampled=0,superseded=0;
 static void event(const char* tag,const AdcEvent&e,u64 t,int actual=-1,u16 pc=0){
   step_out<<tag<<';'<<dec<<e.id<<';'<<e.req<<';'<<e.at<<';'<<t<<';'<<e.ch<<';'<<e.raw<<';'
           <<actual<<';'<<hex<<pc<<'\n';
 }
 void queue(AdcEvent e){
   q.push_back(e);sort(q.begin(),q.end(),[](const auto&a,const auto&b){return a.at!=b.at?a.at<b.at:a.ch<b.ch;});
   ++accepted;event("QUEUED",e,e.req);
 }
 void apply(mcs96_device& d){
   assert(!q.empty()&&q.front().at<=d.cycles);
   auto e=q.front();q.erase(q.begin());auto& last=active[e.ch];
   if(last.id&&!last.sampled){++superseded;event("SUPERSEDED_NO_SAMPLE",last,d.cycles);}
   // Only the external raw analog input. No guest RAM, PC, or calibration writes.
   apply_event(d,Change{e.at,"ADC",e.ch,e.raw});
   e.applied=d.cycles;last=e;++applied;
   event("APPLIED",e,d.cycles,d.analog[e.ch],d.PPC);
 }
 void sample(u64 t,u16 p,unsigned ch,unsigned raw){
   seen[ch]=true;seen_raw[ch]=raw;seen_cycle[ch]=t;
   auto& e=active[ch];
   if(!e.id||e.sampled)return;
   if(t<e.applied||raw!=e.raw)throw runtime_error("ADC observer disagrees with applied stimulus");
   e.sampled=true;++sampled;event("FIRST_ADC_SAMPLE",e,t,raw,p);
 }
 void seal(u64 t){
   for(const auto&e:active)if(e.id&&!e.sampled)event("UNSAMPLED_AT_END",e,t);
   for(const auto&e:q)event("QUEUED_NOT_APPLIED_AT_END",e,t);
 }
};
static InteractiveADC* live_adc=nullptr;
static bool decimal_arg(const string& s,unsigned& v){
 if(s.empty()||s.size()>8)return false;
 for(unsigned char c:s)if(c<'0'||c>'9')return false;
 v=unsigned(stoul(s));return true;
}''')
edit(" adc_out<<dec<<t<<';'<<hex<<p<<dec<<';'<<unsigned(c)<<';'<<sel<<';'<<v<<'\\n';",r""" adc_out<<dec<<t<<';'<<hex<<p<<dec<<';'<<unsigned(c)<<';'<<sel<<';'<<v<<'\n';
 if(live_adc)live_adc->sample(t,p,c&7,v);""")
edit('(e.kind=="HSI"&&e.id!=1))throw runtime_error("expected only synthetic HSI1/P23/ADC/BOARD");',
    '(e.kind=="HSI"&&e.id!=1)||(e.kind=="ADC"&&e.t!=0))throw runtime_error("base tape must have initial-only ADC; runtime steps use queue");')
edit(' size_t ev=0;function<void(mcs96_device&)> feed=[&](mcs96_device& d){\n  while(ev<events.size()&&events[ev].t<=d.cycles)apply_event(d,events[ev++]);\n };',r''' step_out.open(dir/"adc_requests.csv");
 if(!step_out)throw runtime_error("audit open");
 step_out<<"event;id;host_cycle;target_cycle;actual_cycle;channel;requested_raw;observed_raw;pc_hex\n";
 InteractiveADC sensor;live_adc=&sensor;
 size_t ev=0;function<void(mcs96_device&)> feed=[&](mcs96_device& d){
  for(;;){
   bool base_ready=ev<events.size()&&events[ev].t<=d.cycles;
   bool step_ready=!sensor.q.empty()&&sensor.q.front().at<=d.cycles;
   if(!base_ready&&!step_ready)break;
   // Same-cycle scheduled ADC precedes HSI/P23 as in the static bench tape.
   if(step_ready&&(!base_ready||sensor.q.front().at<=events[ev].t))sensor.apply(d);
   else apply_event(d,events[ev++]);
  }
 };''')
edit(' while(c.cycles<stop&&n<14000000){',' auto advance=[&](unsigned limit){\n while(c.cycles<limit&&n<14000000){')
edit(' }\n row();\n if(!equal(rom.begin()',r''' }
 if(n>=14000000&&c.cycles<limit)failed=true;
 };
 unsigned last_id=0,requests=0;bool finishing=false;
 auto state=[&](const char* status,unsigned id){
   cout<<"{\"status\":\""<<status<<"\",\"id\":"<<dec<<id
       <<",\"model_cycle\":"<<c.cycles<<",\"horizon\":"<<stop
       <<",\"steps\":"<<n<<",\"pending\":"<<sensor.q.size()<<",\"applied\":"<<sensor.applied
       <<",\"sampled\":"<<sensor.sampled<<",\"superseded\":"<<sensor.superseded
       <<",\"rpm_word_4472_raw\":"<<w(0x4472)<<",\"maf_457c_raw\":"<<w(0x457c)
       <<",\"effective_r8c_raw\":"<<w(0x8c)<<",\"final_44d8_raw\":"<<w(0x44d8)
       <<",\"flags_4006_raw\":"<<r(0x4006)<<",\"adc\":[";
   for(unsigned ch=0;ch<8;++ch){
    if(ch)cout<<',';
    cout<<"{\"channel\":"<<ch<<",\"external_raw10\":"<<c.analog[ch]<<",\"sample_raw10\":";
    if(sensor.seen[ch])cout<<sensor.seen_raw[ch]<<",\"sample_cycle\":"<<sensor.seen_cycle[ch];
    else cout<<"null,\"sample_cycle\":null";
    cout<<'}';
   }
   cout<<"]}\n"<<flush;
 };
 cout<<"{\"status\":\"READY\",\"protocol\":\"motronic405-adc-live-v1\",\"model_cycle\":0,\"horizon\":"<<stop<<"}\n"<<flush;
 for(string line;!finishing&&!failed&&getline(cin,line);){
   if(++requests>256||line.size()>128)throw runtime_error("bounded local command session");
   istringstream f(line);string op,id_s,a_s,b_s,c_s,extra;unsigned id=0,a=0,b=0,x=0;
   if(!(f>>op>>id_s)||!decimal_arg(id_s,id)||id==0||id>65535){state("BAD_REQUEST",0);continue;}
   if(id<=last_id){state("REPLAY_REJECTED",id);continue;} last_id=id;
   if(op=="STATUS"){
      if(f>>extra){state("BAD_REQUEST",id);continue;}
      state("STATUS",id);
   }else if(op=="RUN"){
      if(!(f>>a_s)||!decimal_arg(a_s,a)||(f>>extra)){state("BAD_REQUEST",id);continue;}
      if(a<=c.cycles||a>stop){state("RANGE_REJECTED",id);continue;}
      advance(a);
      state(failed?"VM_INCOMPLETE":"REACHED",id);
   }else if(op=="STEP"){
      if(!(f>>a_s>>b_s>>c_s)||!decimal_arg(a_s,a)||!decimal_arg(b_s,b)||!decimal_arg(c_s,x)||(f>>extra)){
       state("BAD_REQUEST",id);continue;
      }
      if(a<=c.cycles||a>=stop||b>7||x>1023){state("RANGE_REJECTED",id);continue;}
      if(sensor.q.size()>=16||sensor.accepted>=64){state("QUEUE_CAP",id);continue;}
      if(any_of(sensor.q.begin(),sensor.q.end(),[&](const auto&e){return e.at==a&&e.ch==b;})){
       state("SLOT_CONFLICT",id);continue;
      }
      sensor.queue(AdcEvent{id,b,x,c.cycles,a,0,false});state("QUEUED",id);
   }else if(op=="FINISH"){
      if(f>>extra){state("BAD_REQUEST",id);continue;}
      if(c.cycles<stop||!sensor.q.empty()){state("NOT_AT_HORIZON",id);continue;}
      finishing=true;
   }else state("BAD_REQUEST",id);
 }
 sensor.seal(c.cycles);row();
 if(!equal(rom.begin()''')
edit(' summary<<report.str();cout<<report.str();\n return !(!failed&&checksum&&c.cycles>=stop&&ev==events.size());',
r''' summary<<report.str();
 const bool sealed=finishing&&!failed&&checksum&&c.cycles>=stop&&ev==events.size()&&sensor.q.empty();
 if(finishing)state(sealed?"SEALED_STOCK":"VM_INCOMPLETE",last_id);
 return sealed?0:1;''')

edit(' mcs96_device c;\n copy(rom.begin()',r''' u64 last_hsi=0;bool last_level=false,cam_pulses=false;
 for(const auto&e:events){
   if(e.kind=="P23"&&e.t)cam_pulses=true;
   if(e.kind!="HSI")continue;
   if((!last_hsi&&(e.t<120615||e.t>128000)) ||
      (last_hsi&&(e.t<=last_hsi||e.t-last_hsi>40000)) || bool(e.v)==last_level)
     throw runtime_error("HSI tape discontinuity/outside v1 clock profile");
   last_hsi=e.t;last_level=e.v;
 }
 if((last_hsi&&stop-last_hsi>40000)||(!last_hsi&&cam_pulses))
   throw runtime_error("finite HSI event horizon does not match run");
 mcs96_device c;
 copy(rom.begin()''')
edit(' for(string line;!finishing&&!failed&&getline(cin,line);){\n   if(++requests>256||line.size()>128)throw runtime_error("bounded local command session");',r''' auto bounded_line=[](string& s){
   s.clear();
   for(char ch;cin.get(ch);){
    if(ch=='\n')return true;
    if(s.size()>=128)throw runtime_error("oversized local command");
    s.push_back(ch);
   }
   if(!s.empty())throw runtime_error("partial local command");
   return false;
 };
 for(string line;!finishing&&!failed&&bounded_line(line);){
   if(++requests>256)throw runtime_error("bounded local command session");''')
edit('(!failed&&checksum&&c.cycles>=stop&&ev==events.size()?"complete":"incomplete")','(finishing&&!failed&&checksum&&c.cycles>=stop&&ev==events.size()?"complete":"incomplete")')
out.write_text(s)
