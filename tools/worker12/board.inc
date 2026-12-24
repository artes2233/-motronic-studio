struct Board58 {
 // Independent RX pins and TX latches. No firmware addresses or PC tests.
 bool paired=false,enabled=false,high=true,pending=false,rearm=false;
 unsigned latency=0,pos=0,frames=0,early=0,bad=0,acks=0;
 u64 due=0,last=0; unsigned aborted=0,pairs=0,stream=0,length=9;
 u8 in0=0,in1=0,tx0=0,tx1=255;
 unsigned tests=0; u8 test[6]{}; // six-byte 88 77 packet: one injector pulse ordered by the workshop test
 u8 bytes[9]{},complete[9]{}; unsigned size=0;u64 stamp=0;
 void advance(u64 t){
  if(pos && t-last>12000 && (!pending || t>=due+12000)){
   ++aborted;pending=false;pos=0;length=9;high=true;
  }
  if(pending && t>=due){
   pending=false; high=!high; ++acks;
   if(pos==2&&bytes[0]==0x88&&bytes[1]==0x77)length=6;
   if(pos==length){
    if(length==6){++tests;for(unsigned i=0;i<6;++i)test[i]=bytes[i];}else{
    stamp=due;size=length;for(unsigned i=0;i<size;++i)complete[i]=bytes[i];
    if(length==5)++stream;else{
    ++frames;if(bytes[0]!=0x55||bytes[1]!=0xaa)++bad;}}
    pos=0;rearm=true;due+=2048;length=9;
   }
  }
  if(rearm && t>=due){high=true;rearm=false;}
 }
 void write(u64 t,u16 addr,u8 v){
  advance(t);
  if(addr==0x6041){tx1=v;return;}
  if(addr!=0x6040)return;
  // The final duplicated strobe can follow the ACK, even after an IRQ.
  // A single matching repeat in the rearm interval belongs to that packet.
  if(latency && rearm && size==5 && !paired && v==tx0 && last){
   ++pairs;paired=true;last=t;return;
  }
  if(latency && pos && v==tx0 && last &&
      (t-last<=20 || (length==5 && pos>=3 && t-last<10000 && !paired))){
   ++pairs;paired=true;if(pos==1)length=5;last=t;return;
  }
  paired=false;last=t;tx0=v;
  if(!latency)return;
  if(pending||rearm){++early;return;}
  bytes[pos++]=v;pending=true;due=t+latency;
 }
 void configure(unsigned v){
  *this=Board58{};enabled=true;latency=v;
 }
};
Board58 board;
