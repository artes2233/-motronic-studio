// Host-side candidate. Ticket is local metadata, NOT a native protocol field.
// Caller must bind it when issuing request and guarantee ordered qualified writes.
// A new session requires actual transport isolation; never relabel old bytes.
struct EpochShadow {
 struct Ticket {u64 generation=0, sequence=0;u16 address=0,length=0;};
 Shadow shadow;
 u64 generation=0,sequence=0,last_event=0;
 bool live=false, pending=false;
 Ticket current{};
 static bool equal(Ticket a,Ticket b){return a.generation==b.generation&&a.sequence==b.sequence&&a.address==b.address&&a.length==b.length;}
 void invalidate(){shadow.invalidate();live=false;pending=false;current={};}
 bool restart(bool transport_isolated,u64 t){
  invalidate();if(!transport_isolated||generation==UINT64_MAX)return false;
  ++generation;sequence=0;last_event=t;shadow.restart();live=true;return true;
 }
 bool ordered(u64 t){if(!live)return false;if(t<last_event){invalidate();return false;}last_event=t;return true;}
 bool write(u64 t,u16 address,u8 value){
  if(!ordered(t))return false;
  if(address<0x4000||address>=0x6000){invalidate();return false;}
  shadow.write(t,address,value);return true;
 }
 bool request(u64 t,u16 a,u16 n,Ticket& out){
  if(!ordered(t)||pending||!n||n>24||a<0x4000||unsigned(a)+n>0x6000||sequence==UINT64_MAX)return false;
  // Native CMD03 tested ranges: avoid sensitive protocol work area.
  if(a<0x46b9&&unsigned(a)+n>0x4672)return false;
  current={generation,++sequence,a,n};pending=true;out=current;return true;
 }
 bool response(u64 t,Ticket ticket,const std::vector<u8>& bytes){
  if(!live||!pending||!equal(ticket,current))return false;
  if(!ordered(t)||bytes.size()!=current.length){invalidate();return false;}
  for(unsigned i=0;i<bytes.size();++i)shadow.seed(t,current.address+i,bytes[i]);
  pending=false;current={};return true;
 }
};
