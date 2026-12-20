// External receiver model: qualified writes from start of this observation epoch are
// authoritative; an older serial snapshot never replaces one. No VM memory input.
struct Shadow {
 struct Cell {u8 v=0;bool known=false,write=false;u64 ts=0;};
 std::array<Cell,8192> cells{};
 bool gap=false;
 void invalidate(){cells={};gap=true;}
 void restart(){cells={};gap=false;}
 void write(u64 t,u16 a,u8 v){if(gap||a<0x4000||a>=0x6000)return;cells[a-0x4000]={v,true,true,t};}
 void seed(u64 t,u16 a,u8 v){if(gap||a<0x4000||a>=0x6000)return;auto& c=cells[a-0x4000];if(!c.write)c={v,true,false,t};}
};
