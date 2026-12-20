// External byte client FSM: accepts bytes/time only, no ECU pointers/registers.
struct ExternalClient{
 enum Phase{KEYWORDS,ID,REQACK,ANSWER,DONE,FAILED,CLOSING};
 Phase phase=KEYWORDS;unsigned keypos=0,reqpos=0;std::vector<u8> block,id,answer;
 struct Req{u8 cmd,param,type,len;u16 address=0;};
 std::vector<Req> plan; unsigned plan_index=0,generation=0;std::bitset<256> used; std::vector<u8> request{4,2,8,0,3};
 unsigned response_type=0xfb,response_length=6,snap_blocks=0,snap_bytes=0;
 std::ofstream* snap_log=nullptr;
 void setup(unsigned gen){
  generation=gen;
  unsigned pad=std::getenv("NOPS")?std::stoul(std::getenv("NOPS")):0;
  if(pad>2)throw std::runtime_error("NOPS range");
  for(unsigned round=0;round<5;++round){
    plan.push_back({3,2,0xfd,6,0x457c});
    for(unsigned i=0;i<pad;i++)plan.push_back({9,0,0,0});
    plan.push_back({8,0,0xfb,6});
    for(unsigned i=0;i<pad;i++)plan.push_back({9,0,0,0});
    plan.push_back({7,0,0xfc,0});
    for(unsigned i=0;i<5;i++)plan.push_back({9,0,0,0});
  }
  if(!next_snapshot())throw std::runtime_error("empty plan");
 }
 bool issue(u64 t){
  if(used[request[1]]){fail("sequence reuse");return false;}
  used[request[1]]=true;reqpos=1;phase=REQACK;send(t+after_id,request[0],ninth);return true;
 }
 bool next_snapshot(){
  if(plan_index>=plan.size())return false;
  auto q=plan[plan_index++];
  request=q.cmd==3?std::vector<u8>{6,request[1],q.cmd,q.param,u8(q.address>>8),u8(q.address),3}:
            q.cmd==8?std::vector<u8>{4,request[1],q.cmd,q.param,3}:std::vector<u8>{3,request[1],q.cmd,3};
  response_type=q.type;response_length=q.len;return true;
 }
 u64 gap=3200,after_id=80000;bool ninth=false;
 std::function<void(u64,u8,bool)> send;
 void fail(const char* s){std::cerr<<"CLIENT_FAIL,"<<s<<"\n";phase=FAILED;}
 void input(u64 t,int v){
  if(phase==DONE||phase==FAILED||phase==CLOSING)return;
  if(v<0){fail("framing");return;}
  u8 b=v;
  std::cerr<<std::dec<<"CLIENT_RX,"<<t<<","<<std::hex<<unsigned(b)<<","<<unsigned(phase)<<"\n";
  if(phase==KEYWORDS){
   const u8 keys[]={0x55,0x00,0x81};
   if(b!=keys[keypos]){fail("keyword");return;}
   if(++keypos==3){send(t+gap,u8(~b),ninth);phase=ID;}return;
  }
  if(phase==REQACK){
   if(reqpos==0||reqpos>=request.size()||b!=u8(~request[reqpos-1])){fail("request complement");return;}
   send(t+gap,request[reqpos++],ninth);
   if(reqpos==request.size())phase=request[2]==6?CLOSING:ANSWER;
   return;
  }
  // Length byte includes itself through last payload, plus terminator.
  if(block.empty()&&(b<3||b>31)){fail("invalid block length");return;}
  block.push_back(b);
  if(block.size()<=block[0]){send(t+gap,u8(~b),ninth);return;}
  if(block.size()!=size_t(block[0])+1||b!=3){fail("bad terminator");return;}
  if(phase==ID){
   if(block[2]!=0xf6){fail("id type");return;}
   id=block;block.clear();issue(t);
  }else if(phase==ANSWER){
   if((response_type&&block[2]!=response_type)||(request[2]==9&&block[2]!=0x09&&block[2]!=0xfc)||block[1]!=u8(request[1]+1)||(response_length&&block.size()!=response_length)){fail("response format");return;}
   answer=block;
   if(snap_log){*snap_log<<std::dec<<t<<';'<<std::dec<<generation<<';'<<std::hex<<unsigned(request[2])<<';'<<unsigned(block[2])<<';'<<unsigned(request[2]==3?request[4]*256+request[5]:0)<<';'<<unsigned(request[2]==3||request[2]==8?request[3]:0)<<';'<<unsigned(block[1])<<';';for(unsigned i=3;i+1<block.size();i++)*snap_log<<unsigned(block[i])<<' ';*snap_log<<'\n';}
   snap_blocks++;snap_bytes+=block.size()-4;request[1]+=2;block.clear();
   if(next_snapshot()){issue(t);return;}
   phase=DONE;std::cerr<<std::dec<<"CLIENT_DONE,"<<t<<"\n";
  }
 }
};
// Ideal receiver: exact external falling edge, independent center samples.
// No sub-bit analog/prescaler model; register events use candidate API.
struct IdealRx{
 struct Packet{u64 start;u8 data;bool ninth;bool stop;};
 std::vector<Packet> q;size_t next=0;unsigned pos=0,mode=0;bool drop=false;u8 rx=0;bool rb=false;
 u64 bit=320;
 std::ofstream* log=nullptr;
 void schedule(u64 t,u8 v,bool n,bool stop=true){
  if(!q.empty()&&t<q.back().start+11*bit)throw std::runtime_error("overlapping client frames");
  q.push_back({t,v,n,stop});if(log)*log<<"TX;"<<std::dec<<t<<';'<<std::hex<<unsigned(v)<<';'<<n<<';'<<stop<<"\n";
 }
 static bool value(const Packet& p,u64 t,u64 bit){
  if(t<p.start)return true;auto i=(t-p.start)/bit;
  if(i==0)return false;if(i<=8)return (p.data>>(i-1))&1;if(i==9)return p.ninth;if(i==10)return p.stop;return true;
 }
 void advance(mcs96_device& d){
  while(next<q.size()){
   auto& p=q[next];u64 at=p.start+pos*bit+(pos==0?0:bit/2);
   if(d.cycles<at)return;
   if(pos==0){mode=d.con&3;drop=!(d.con&8)||mode!=3;rx=0;rb=false;}
   else if((d.con&3)!=mode||!(d.con&8))drop=true;
   if(pos>=1&&pos<=8)rx|=value(p,at,bit)<<(pos-1);
   if(pos==9){rb=value(p,at,bit);if(!drop){d.receive9(rx,rb);if(log)*log<<"RX;"<<std::dec<<d.cycles<<';'<<std::hex<<unsigned(rx)<<';'<<rb<<";0\n";}}
   if(pos==10){if(!drop&&!value(p,at,bit))d.status|=16;if(log)*log<<"STOP;"<<std::dec<<d.cycles<<';'<<drop<<';'<<value(p,at,bit)<<";0\n";next++;pos=0;}else ++pos;
  }
 }
};
