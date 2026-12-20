// Serialized SPSC reference: producer-captured token, sole consumer, NOT thread-safe.
struct Bridge {
 struct Event{u64 generation,time;int byte;};
 static constexpr unsigned capacity=32;
 ExternalClient client;
 EpochShadow epochs;
 EpochShadow::Ticket ticket{};
 std::deque<Event> queue;
 std::bitset<256> used;
 u64 dropped=0,requests=0,transmits=0,wraps=0,commits=0;
 bool overflow=false;
 void invalidate(){
  epochs.invalidate();client.phase=ExternalClient::FAILED;
  client.block.clear();client.answer.clear();ticket={};
 }
 bool start(bool fresh,u64 t,unsigned lo,unsigned hi){
  invalidate();queue.clear();overflow=false;
  if(!fresh||lo<0x4000||lo>=hi||hi>0x6000||!epochs.restart(fresh,t))return false;
  client=ExternalClient{};used.reset();
  client.setup_snapshot(lo,hi);
  client.send=[this](u64,u8,bool){assert(epochs.live);++transmits;};
  client.authorize_request=[this](u64 t,u8 seq,u16 addr,u16 len){
   if(used[seq]){++wraps;invalidate();return false;}
   if(!epochs.request(t,addr,len,ticket)){invalidate();return false;}
   used[seq]=true;++requests;return true;
  };
  client.accept_frame=[this](u64 t,const std::vector<u8>& frame){
   std::vector<u8> payload(frame.begin()+3,frame.end()-1);
   if(!epochs.response(t,ticket,payload)){invalidate();return false;}
   ++commits;ticket={};return true;
  };
  return true;
 }
 bool push(Event e){
  if(!epochs.live||e.generation!=epochs.generation){++dropped;return false;}
  if(overflow)return false;
  if(queue.size()==capacity){overflow=true;return false;}
  queue.push_back(e);return true;
 }
 void drain(){
  if(overflow){queue.clear();invalidate();return;}
  while(!queue.empty()){
   auto e=queue.front();queue.pop_front();
   if(!epochs.live||e.generation!=epochs.generation){++dropped;continue;}
   if(!epochs.ordered(e.time)){invalidate();continue;}
   client.input(e.time,e.byte);
   if(client.phase==ExternalClient::FAILED)invalidate();
  }
 }
 bool write(u64 t,u16 address,u8 value){
  if(overflow){drain();return false;}
  if(!epochs.write(t,address,value)){invalidate();return false;}
  return true;
 }
};
