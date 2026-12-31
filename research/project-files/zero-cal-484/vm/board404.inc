struct Board58 { // 0440 byte link with the P1.6 handshake: every accepted byte toggles the line
 bool enabled=true,high=true,pending=false; unsigned latency=32,pos=0,frames=0,early=0,aborted=0; u64 due=0,last=0;
 u8 in0=0xBB,in1=0xFF,tx0=0; std::vector<u8> cur; std::vector<std::vector<u8>> log; u64 stream=0;
 void advance(u64 t){ if(pending&&t>=due){pending=false;high=!high;}
  if(!cur.empty()&&t-last>9000&&!pending){if(cur.size()&1){high=true;++aborted;}log.push_back(cur);if(log.size()>4000)log.erase(log.begin(),log.begin()+2000);cur.clear();++frames;} }
 void write(u64 t,u16 a,u8 v){ advance(t); if(a!=0x440)return; if(!cur.empty()&&v==tx0&&t-last<=40){return;} last=t;tx0=v;
  if(pending){++early;return;} cur.push_back(v);pending=true;due=t+latency; }
};
Board58 board;
