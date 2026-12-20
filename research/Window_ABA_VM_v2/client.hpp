// Test client: no access to the VM, only simulated time and received octets.
// Fixed lab cell, no arbitrary address, file or serial transport.
struct Client {
 string plan;
 Bytes queue,stream;
 unsigned frames=0,commands=0,reads=0,phase=0,cancelled=0;
 u64 first=0,last=0,due=0,disconnected=0;
 bool waiting=false,failed=false;
 explicit Client(string s):plan(s){}
 void fail(u64 t){ev(t,"client_abort",phase);failed=true;queue.clear();}
 void frame(u64 t){
  ++frames;if(!first)first=t;last=t;ev(t,"AA55",frames);
  if(waiting||!queue.empty()){fail(t);return;}
  if(failed||plan=="idle"||frames%4||phase>=5)return;
  if(plan=="loss"&&phase==3&&t<disconnected+8000000)return;
  if(plan=="loss"&&phase==3)ev(t,"reconnect");
  if(plan=="read"||phase%2==0)queue={0x52,0x2c,0x58,1};
  else if(phase==1)queue={0x57,0x2c,0x58,86};
  else queue={0x42,0x2c,0x58,1,85};
  u8 x=0;for(auto v:queue)x^=v;queue.push_back(x);
  due=t+48000;
 }
 void on_byte(u64 t,u8 b){
  if(!queue.empty()){
   if(due>t&&queue.size()>=5){cancelled++;queue.clear();ev(t,"cancel");}
   else fail(t);
  }
  stream.push_back(b);
  if(stream[0]==0xaa){
   if(stream.size()==2&&b!=0x55)fail(t);
   if(stream.size()==26){
    if(sum8(stream,2)!=b)fail(t);else frame(t);
    stream.clear();
   }
  }else if(stream[0]==0x5b){
   if(stream.size()==6){
    u8 value=stream[4];
    if(!waiting||stream[1]!=0x2c||stream[2]!=0x58||stream[3]!=1||
       b!=sum8(stream,1)||value!=(phase==2?86:85))fail(t);
    else{
     waiting=false;reads++;ev(t,"reply",value,phase);
     if(plan!="read")++phase;
     if(phase==3&&plan=="loss"){disconnected=t;ev(t,"disconnect");}
    }
    stream.clear();
   }
  }else {fail(t);stream.clear();}
 }
 int outbound(u64 t){
  if(failed||queue.empty()||t<due)return -1;
  u8 v=queue.front();queue.erase(queue.begin());ev(t,"client_byte",v,phase);
  due=t+56000;
  if(queue.empty()){
   ++commands;
   if(phase%2==0)waiting=true;else ++phase;
  }
  return v;
 }
};
