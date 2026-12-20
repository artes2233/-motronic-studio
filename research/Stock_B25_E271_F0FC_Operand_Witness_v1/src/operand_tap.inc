/* Host-side passive witness, fixed stock test window and scalar allowlist.
   It observes only values already read/written by the stock VM. No data is supplied to the CPU. */
static constexpr u64 witness_lo=2700000,witness_hi=2900000;
static bounded::File operand_steps,operand_bytes;
static unsigned witness_step=0,witness_events=0,witness_steps=0;
static u64 witness_before=0, witness_fetch_tick=0;
static u16 witness_requested=0,witness_pc=0;
static bool witness_active=false,witness_fetched=false;
static void witness_begin(unsigned s,u64 t,u16 requested){
 witness_active=t>=witness_lo&&t<witness_hi;
 witness_step=s;witness_before=t;witness_requested=requested;
 witness_fetched=false;witness_fetch_tick=0;witness_pc=0;
}
static void witness_fetch(u64 t,u16 pc){
 if(!witness_active)return;
 if(witness_fetched)throw runtime_error("multiple fetches in one stock step");
 witness_fetched=true;witness_fetch_tick=t;witness_pc=pc;
}
static bool witness_watched(u16 a,u16 pc){
 // Always observe the addresses needed for exact last-write linkage in this one window.
 if(a==0x8c||a==0x8d||a==0xcd||a==0xd2||a==0xd3||a==0x457c||a==0x457d||
   a==0x44ce||a==0x44cf||a==0x44d0||a==0x44d1||a==0x44d2||a==0x44d3||
   a==0x4472||a==0x4473||a==0x4661||a==0x4662)return true;
 // Register operands only while the selected stock calculation, publisher and lookup run.
 const bool calc=pc>=0xe271&&pc<=0xe2e8;
 const bool publish=pc>=0xbeae&&pc<=0xbec8;
 const bool lookup=(pc>=0x363d&&pc<=0x3740)||pc==0x9a52||pc==0x9a55;
 if((calc||publish||lookup)&&(a>=0x18&&a<=0x6f))return true;
 if(lookup&&(a==0x8228||a==0x8229||a==0xf904||a==0xf905||(a>=0xf11c&&a<0xf1dc)))return true;
 return false;
}
static void witness_byte(u64 t,u16 p,u16 requested,u16 effective,u8 old,u8 raw,bool wr){
 if(!witness_active||!witness_watched(effective,witness_fetched?witness_pc:0))return;
 if(++witness_events>32000)throw runtime_error("operand event bound");
 operand_bytes<<dec<<witness_events<<';'<<witness_step<<';'<<t<<';'<<(witness_fetched?"OP":"ENTRY")<<';'
   <<hex<<p<<';'<<requested<<';'<<effective<<dec<<';'<<(wr?'W':'R')<<';'<<unsigned(old)<<';'<<unsigned(raw)<<'\n';
}
static void witness_end(const mcs96_device& c){
 if(!witness_active)return;
 if(++witness_steps>24000)throw runtime_error("operand step bound");
 operand_steps<<dec<<witness_step<<';'<<witness_before<<';'<<witness_fetch_tick<<';'<<c.cycles<<';'<<int(witness_fetched)<<';'
   <<hex<<witness_requested<<';'<<witness_pc<<';'<<c.PPC<<';'<<c.PC<<dec<<'\n';
}

