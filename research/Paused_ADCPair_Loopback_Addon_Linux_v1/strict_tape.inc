static constexpr unsigned LAB_HORIZON=4321019;
static unsigned decimal(const string& s,unsigned maxval){
 if(s.empty()||s.size()>8||(s.size()>1&&s[0]=='0'))throw runtime_error("not a canonical decimal");
 for(const unsigned char c:s)if(c<'0'||c>'9')throw runtime_error("not a decimal");
 const auto v=stoul(s);if(v>maxval)throw runtime_error("decimal range");
 return unsigned(v);
}
struct Change{u64 t;string kind;unsigned id,v;};
static vector<Change> scenario(fs::path p){
 vector<Change> expected={{0,"BOARD",0,32},{0,"P23",0,1}};
 const unsigned raw[]={433,222,349,444,555,666,777,888};
 for(unsigned i=0;i<8;++i)expected.push_back({0,"ADC",i,raw[i]});
 for(unsigned g=0,base=120000;base+2000<LAB_HORIZON;++g,base+=240000){
  for(unsigned k=1;k<=116&&base+2000*k<LAB_HORIZON;++k)expected.push_back({base+2000*k,"HSI",1,k&1});
  if(g&1){
   if(base+6000<LAB_HORIZON)expected.push_back({base+6000,"P23",0,0});
   if(base+11000<LAB_HORIZON)expected.push_back({base+11000,"P23",0,1});
  }
 }
 stable_sort(expected.begin()+10,expected.end(),[](const Change&a,const Change&b){
  return a.t!=b.t?a.t<b.t:a.kind=="HSI"&&b.kind=="P23";
 });
 const auto data=readfile(p);
 string bytes;
 for(const auto&e:expected)bytes+=to_string(e.t)+";"+e.kind+";"+to_string(e.id)+";"+to_string(e.v)+"\n";
 if(bytes!=string(data.begin(),data.end()))throw runtime_error("exact initial-only tape required");
 return expected;
}
static void apply_event(mcs96_device& c,const Change& e){
 if(e.kind=="P23"){c.external_p23=e.v;return;}
 if(e.kind=="BOARD"){
  if(e.t||c.board.enabled)throw runtime_error("BOARD startup only");
  c.board.configure(e.v);return;
 }
 if(e.kind=="ADC"&&!e.t&&e.id<8&&e.v<=1023){c.analog[e.id]=e.v;return;}
 if(e.kind=="HSI"&&e.id==1){c.hsi_pin(1,e.v);return;}
 throw runtime_error("unsupported initial tape event");
}

