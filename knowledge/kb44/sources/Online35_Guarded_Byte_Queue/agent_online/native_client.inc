// External byte client FSM: accepts bytes/time only, no ECU pointers/registers.
struct ExternalClient{
 enum Phase{KEYWORDS,ID,REQACK,ANSWER,DONE,FAILED};
 Phase phase=KEYWORDS;unsigned keypos=0,reqpos=0;std::vector<u8> block,id,answer;
 std::vector<u8> request{4,2,8,0,3}; unsigned response_type=0xfb,response_length=6;unsigned snap_addr=0,snap_end=0,snap_blocks=0,snap_bytes=0;std::ofstream* snap_log=nullptr;std::function<void(u64,u16,u8)> seed_callback;
 void setup_snapshot(unsigned lo,unsigned hi){snap_addr=lo;snap_end=hi;request={6,2,3,0,0,0,3};response_type=0xfd;next_snapshot();}
 bool next_snapshot(){if(snap_addr>=0x4672&&snap_addr<0x46b9)snap_addr=0x46b9;if(snap_addr>=snap_end)return false;unsigned l=std::min(24u,snap_end-snap_addr);if(snap_addr<0x4672)l=std::min(l,0x4672u-snap_addr);request[3]=l;request[4]=snap_addr>>8;request[5]=snap_addr&255;response_length=l+4;return true;}
 std::function<bool(u64,u8,u16,u16)> authorize_request;
 std::function<bool(u64,const std::vector<u8>&)> accept_frame;
 bool issue(u64 now){
  if(authorize_request&&!authorize_request(now,request[1],snap_addr,request[3])){fail("request not authorized");return false;}
  reqpos=1;phase=REQACK;send(now+after_id,request[0],ninth);return true;
 }
 u64 gap=3200,after_id=80000;bool ninth=false;
 std::function<void(u64,u8,bool)> send;
 void fail(const char* s){std::cerr<<"CLIENT_FAIL,"<<s<<"\n";phase=FAILED;}
 void input(u64 t,int v){
  if(phase==DONE||phase==FAILED)return;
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
   if(reqpos==request.size())phase=ANSWER;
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
   if(block[2]!=response_type||block[1]!=u8(request[1]+1)||block.size()!=response_length){fail("response format");return;}
   if(accept_frame&&!accept_frame(t,block)){fail("response denied");return;}
   answer=block;
   if(snap_end){
    unsigned l=request[3];for(unsigned i=0;i<l;i++){if(seed_callback)seed_callback(t,snap_addr+i,block[i+3]);if(snap_log)*snap_log<<std::dec<<t<<';'<<std::hex<<snap_addr+i<<';'<<unsigned(block[i+3])<<'\n';}
    snap_blocks++;snap_bytes+=l;snap_addr+=l;request[1]+=2;block.clear();
    if(next_snapshot()){issue(t);return;}
   }
   phase=DONE;std::cerr<<std::dec<<"CLIENT_DONE,"<<t<<"\n";
  }
 }
};
