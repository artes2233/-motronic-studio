// Passive data-read observer for ONE B25 table, no device/transport.
// One profile-pinned one-shot volatile change is allowed in the treated VM only.
namespace qual {
static constexpr unsigned DESC=0x823a, SLOT=0xf910, MAP=0xf20a, BODY=0xf21b, END=0xf245;
static constexpr unsigned CELL=0xf22c, OLD_RAW=85, NEW_RAW=86;
static constexpr unsigned CALL_ID=33, ARM_STEP=220506;
static constexpr u64 ARM_TICK=2907092;
static bounded::File calls, reads, changes, io;
static unsigned ios=0, committed=0, restored=0, selected_reads=0, load_source=0;
static unsigned serial=0,active=0,following=0,ns=0,hits=0;
static bool treat=false,inside=false,changed=false;
static u64 entry_tick=0;
static u8 input_cd=0,input_cb=0;
static void die(const char*m){throw runtime_error(m);}
static void must(bool x,const char*m){if(!x)die(m);}
static unsigned byte(mcs96_device& c,unsigned a){return c.mem[a];}
static unsigned word(mcs96_device& c,unsigned a){return c.mem[a]|(c.mem[a+1]<<8);}
static void init(const fs::path&dir,const vector<u8>&rom,bool mode){
 treat=mode;
 must(rom[DESC-0x8000]==0x42&&rom[DESC-0x8000+1]==0x20&&rom[SLOT-0x8000]==0x0a&&rom[SLOT-0x8000+1]==0xf2,"descriptor/slot");
 calls.open(dir/"map_calls.csv");
 calls<<"tick;step;call_id;phase;pc;next;cd;cb;r27;r1a;rw6e;q8_8;ram4663;ram44cc;r68;w68_plus_0x16;w4472;b465b;flag4006\n";
 reads.open(dir/"map_reads.csv");
 reads<<"seq;tick;step;call_id;pc;cpu_addr;raw\n";
 changes.open(dir/"vm_transactions.csv");
 changes<<"tick;step;call_id;phase;pc;cpu_addr;before;after;rom_delta_bytes\n";
 io.open(dir/"fallback_io.csv");
 io<<"seq;tick;step;source_call_id;kind;pc;cpu_addr;raw\n";
}
static void native_read(u64 t,u16 p,u16 a,u8 v){
 if(active&&((a>=MAP&&a<END)||a==DESC||a==DESC+1||a==SLOT||a==SLOT+1)){
  reads<<dec<<++ns<<';'<<t<<';'<<hits<<';'<<active<<';'<<hex<<p<<';'<<a<<dec<<';'<<unsigned(v)<<'\n';
  if(inside&&a==CELL){
    must(active==CALL_ID&&(p==0x3703||p==0x3722)&&v==NEW_RAW,"qualified body load");
    ++selected_reads;
  }
 }
 if(following&&(a==0xea16||a==0xea17)){
   io<<dec<<++ios<<';'<<t<<';'<<hits<<';'<<following<<";r;"<<hex<<p<<';'<<a<<dec<<';'<<unsigned(v)<<'\n';
 }
 if((a==0x44cc||a==0x44cd)&&p==0xe0b6){
   io<<dec<<++ios<<';'<<t<<';'<<hits<<';'<<load_source<<";r;"<<hex<<p<<';'<<a<<dec<<';'<<unsigned(v)<<'\n';
 }
}
static void native_write(u64 t,u16 p,u16 a,u8 v){
 unsigned src=p==0xc356?following:0;
 if(p!=0xc356)load_source=0;
 io<<dec<<++ios<<';'<<t<<';'<<hits<<';'<<src<<";w;"<<hex<<p<<';'<<a<<dec<<';'<<unsigned(v)<<'\n';
}
static void state(mcs96_device&c,u64 t,unsigned n,unsigned id,const char* what,u16 p){
 auto w68=word(c,0x68);
 must(w68<=65512u,"unsafe pointer");
 calls<<dec<<t<<';'<<n<<';'<<id<<';'<<what<<';'<<hex<<p<<';'<<c.PC<<dec<<';'
 <<unsigned(input_cd)<<';'<<unsigned(input_cb)<<';'<<byte(c,0x27)<<';'<<word(c,0x1a)<<';'
 <<word(c,0x6e)<<';'<<word(c,0x48)<<';'<<byte(c,0x4663)<<';'<<word(c,0x44cc)<<';'
 <<w68<<';'<<word(c,w68+0x16)<<';'<<word(c,0x4472)<<';'<<byte(c,0x465b)<<';'<<byte(c,0x4006)<<'\n';
}
static unsigned changed_bytes(mcs96_device&c,const vector<u8>&rom){
 unsigned changed_count=0;
 for(unsigned k=0;k<rom.size();++k){
   if(c.mem[k+0x8000]==rom[k])continue;
   must(k+0x8000==CELL,"wrong byte changed");++changed_count;
 }
 return changed_count;
}
static void txn(mcs96_device&c,unsigned n,const char*phase,unsigned before_raw,unsigned after_raw,unsigned diffs){
 changes<<dec<<c.cycles<<';'<<n<<';'<<CALL_ID<<';'<<phase<<';'<<hex<<c.PC<<';'<<CELL<<dec<<';'
 <<before_raw<<';'<<after_raw<<';'<<diffs<<'\n';
}
static void before(mcs96_device&c,const vector<u8>&rom,unsigned n){
 hits=n;
 if(!treat||committed)return;
 if(c.cycles>ARM_TICK)die("qualified trigger missed");
 if(n!=ARM_STEP||c.cycles!=ARM_TICK)return;
 must(c.PC==0xc316&&active==CALL_ID&&entry_tick==ARM_TICK&&input_cd==45&&input_cb==35&&
      word(c,0x1a)==DESC&&word(c,0x6e)==0xf8ce&&byte(c,0x27)==68&&byte(c,0x4006)==68&&
      word(c,0x4472)==7200&&byte(c,0x465b)==155&&word(c,0xea16)==43478,
      "strict natural qualification context");
 must(changed_bytes(c,rom)==0&&c.mem[CELL]==OLD_RAW,"expected unchanged virtual ROM");
 // No guest writer or generic address interface: exactly one private VM-array byte.
 c.mem[CELL]=NEW_RAW;
 must(changed_bytes(c,rom)==1,"isolated one byte delta");
 inside=true;committed=1;
 txn(c,n,"APPLY_PRIVATE_VM",OLD_RAW,NEW_RAW,1);
}
static void after(mcs96_device&c,const vector<u8>&rom,u16 p,u64 t,unsigned n){
 if(inside&&n==ARM_STEP+1)must(p==0xc316&&c.PPC==0xc316&&c.PC==0x363d,"qualified native call not entered");
 if(c.PPC!=p)return;
 if(p==0xc312&&c.PC==0xc316){
   must(!active,"overlapping F20A call");
   active=++serial;
   following=0;
   entry_tick=c.cycles;
   input_cd=c.mem[0xcd];input_cb=c.mem[0xcb];
   must(word(c,0x1a)==DESC && word(c,0x6e)==0xf8ce && !(byte(c,0x27)&1),"F20A qualification context");
   state(c,c.cycles,n,active,"ENTER",p);
 }
 if(p==0xc319&&c.PC==0xc31e&&active){
   must(byte(c,0x4663)==(word(c,0x48)>>8),"store R49");
   state(c,t,n,active,"STORE_4663",p);
   if(inside){
     must(active==CALL_ID&&c.mem[CELL]==NEW_RAW&&selected_reads==2&&
          word(c,0x48)==22688&&c.mem[0x4663]==88&&changed_bytes(c,rom)==1,"expected native data consumption");
     c.mem[CELL]=OLD_RAW;
     must(changed_bytes(c,rom)==0,"restore stock byte");
     inside=false;restored=1;
     txn(c,n,"RESTORE_PRIVATE_VM",NEW_RAW,OLD_RAW,0);
   }
   following=active;active=0;
 }
 if(p==0xc356&&c.PC==0xc35b&&following){
   state(c,t,n,following,"STORE_44CC",p);
   load_source=following;
   following=0;
 }
}
static void done(){
 must(serial!=0,"no natural calls");
 must(!inside&&active==0&&following==0,"incomplete qualification trajectory");
 must((!treat&&committed==0&&restored==0)||(treat&&committed==1&&restored==1&&selected_reads==2),
       "expected single apply and restore");
 calls.finish();reads.finish();changes.finish();io.finish();
}
}

