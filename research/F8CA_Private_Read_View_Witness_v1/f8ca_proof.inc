// Exact native F8C4 observation in a bounded stock VM. No image/guest writer.
namespace f8ca {
static constexpr unsigned MAP=0xf8c4,FIRST=0xf8ca,CELL=0xf8ca,END=0xf8ce,DESC=0x82ca,SLOT=0xf994;
static constexpr unsigned OLD=37,NEW=38;
#include "anchor.inc"
static bounded::File phases,reads,transactions;
static unsigned n_now=0,id=0,active=0,events=0,overrides=0;
static bool treatment=false,filter=false,applied=false,restored=false,in_view=false;
static u8 c9_at_entry=0;
static void require(bool flag,const char* reason){if(!flag)throw runtime_error(reason);}
static unsigned word(const mcs96_device& c,unsigned a){return c.mem[a] | (unsigned(c.mem[a+1])<<8);}
static unsigned w32(const mcs96_device& c,unsigned a){return word(c,a) | (word(c,a+2)<<16);}
static void stock_equal(const mcs96_device& c,const vector<u8>& rom){
 require(equal(rom.begin(),rom.end(),c.mem.begin()+32768),"original guest ROM not identical");
}
static void open(const fs::path& d,const vector<u8>& rom,bool apply){
 require(!apply||KNOWN,"no qualified point compiled; passive only");
 treatment=apply;
 const array<u8,10> table{0xc9,4,5,5,0x70,0x83,37,37,53,53};
 require(equal(table.begin(),table.end(),rom.begin()+MAP-0x8000)&&
      rom[DESC-0x8000]==0xc6&&rom[DESC+1-0x8000]==0&&
      rom[SLOT-0x8000]==0xc4&&rom[SLOT+1-0x8000]==0xf8,"pinned descriptor/slot/geometry");
 phases.open(d/"f8c4_phases.csv");
 phases<<"call_id;phase;tick_before;tick_after;step;pc;next_pc;c9;r1a;rw6e;r48;r54;r56;r57;filter_before_or_after;d2;cd;active_view\n";
 reads.open(d/"f8c4_access.csv");
 reads<<"seq;cycle;step;call_id;kind;pc;cpu_addr;stock_raw;effective_raw;active_view\n";
 transactions.open(d/"f8c4_view.csv");
 transactions<<"call_id;event;cycle;step;pc;cpu_addr;stock_raw;old_effective;new_effective;effective_view_differences;guest_rom_differences\n";
}
static void access(u64 t,u16 p,u16 a,u8 stock,u8 effective,bool w){
 if(stock!=effective){
   require(treatment&&in_view&&active==ANCHOR_CALL&&a==CELL&&stock==OLD&&effective==NEW&&
      p==READ_PC1&&overrides==0,"unexpected private view consumption");
   ++overrides;
 }
 if(!active&&a!=CELL)return;
 reads<<dec<<++events<<';'<<t<<';'<<n_now<<';'<<active<<';'<<(w?"W":"R")<<';'<<hex<<p<<';'<<a
     <<dec<<';'<<unsigned(stock)<<';'<<unsigned(effective)<<';'<<in_view<<'\n';
}
static void mark(const mcs96_device& c,const char* phase,u64 t,unsigned n,u16 p){
 phases<<dec<<active<<';'<<phase<<';'<<t<<';'<<c.cycles<<';'<<n<<';'<<hex<<p<<';'<<c.PC<<dec<<';'
  <<unsigned(c.mem[0xc9])<<';'<<word(c,0x1a)<<';'<<word(c,0x6e)<<';'
  <<word(c,0x48)<<';'<<word(c,0x54)<<';'<<unsigned(c.mem[0x56])<<';'<<unsigned(c.mem[0x57])<<';'
  <<w32(c,0x4526)<<';'<<unsigned(c.mem[0xd2])<<';'<<unsigned(c.mem[0xcd])<<';'<<in_view<<'\n';
}
static void txn(const mcs96_device& c,const char* name,unsigned n,unsigned old,unsigned value,unsigned changed){
 transactions<<dec<<active<<';'<<name<<';'<<c.cycles<<';'<<n<<';'<<hex<<c.PC<<';'<<CELL
    <<dec<<';'<<unsigned(c.mem[CELL])<<';'<<old<<';'<<value<<';'<<changed<<";0\n";
}
static void before(mcs96_device& c,const vector<u8>& rom,unsigned n){
 n_now=n;
 if(!treatment||applied)return;
 require(c.cycles<=ARM_TICK&&n<=ARM_STEP,"qualified natural trigger missed");
 if(c.cycles!=ARM_TICK||n!=ARM_STEP)return;
 require(c.PC==0x935b&&active==ANCHOR_CALL&&c9_at_entry==3&&c.mem[0xc9]==3&&
    word(c,0x1a)==DESC&&word(c,0x6e)==0xf8ce&&w32(c,0x4526)==ANCHOR_ACC&&
    c.mem[0xcd]==ANCHOR_CD&&c.mem[0xd2]==ANCHOR_D2&&c.mem[CELL]==OLD,"qualified natural context not matched");
 stock_equal(c,rom);
 require(!c.private_f8ca_read_view,"view already on");
 c.private_f8ca_read_view=in_view=applied=true;
 txn(c,"APPLY_PRIVATE_DATA_READ_VIEW",n,OLD,NEW,1);
}
static void after(mcs96_device& c,const vector<u8>& rom,u16 p,u64 t,unsigned n){
 if(in_view&&n==ARM_STEP)require(p==0x935b&&c.PPC==p&&c.PC==0x363d,"no original lookup entry");
 if(c.PPC!=p)return;
 if(p==0x9357&&c.PC==0x935b){
   require(!active&&!filter,"overlapping use-site");
   active=++id;c9_at_entry=c.mem[0xc9];
   require(word(c,0x1a)==DESC&&word(c,0x6e)==0xf8ce,"original map context");
   mark(c,"ENTER",t,n,p);
 }
 if(!active)return;
 if(p==0x935b&&c.PC==0x363d)mark(c,"LOOKUP_CALL",t,n,p);
 if(p==0x935e&&c.PC==0x9361){
   require(word(c,0x54)==word(c,0x48),"full Q8.8 R54 stock publication");
   mark(c,"PUBLISH_R54",t,n,p);
   if(in_view){
     require(active==ANCHOR_CALL&&overrides==EXPECTED_READS&&word(c,0x54)==EXPECTED_B_Q8,"no qualified read-to-result");
     stock_equal(c,rom);require(c.private_f8ca_read_view,"private view flag lost");
     c.private_f8ca_read_view=in_view=false;restored=true;
     txn(c,"RESTORE_PRIVATE_DATA_READ_VIEW",n+1,NEW,OLD,0);
   }
 }
 if(p==0x9375&&c.PC==0xbcf7){filter=true;mark(c,"FILTER_CALL",t,n,p);}
 if(filter&&p==0xbcf7&&c.PC==0xbcfa)mark(c,"FILTER_LSB_NORMALIZED",t,n,p);
 if(filter&&p>=0xbcf7&&p<=0xbd2a&&c.PC==0x9378)mark(c,"FILTER_RETURN",t,n,p);
 if(filter&&p==0x9378&&c.PC==0x937d)mark(c,"PUBLISH_FILTER_LOW",t,n,p);
 if(filter&&p==0x937d&&c.PC==0x9382){
   mark(c,"PUBLISH_FILTER_HIGH",t,n,p);
   active=0;filter=false;
 }
}
static void close(const mcs96_device& c,const vector<u8>& rom){
 require(id>0&&!active&&!filter,"no complete observation or terminal partial call");
 require(!in_view&&!c.private_f8ca_read_view,"view not restored");
 require(treatment?(applied&&restored&&overrides==EXPECTED_READS):(!applied&&!restored&&!overrides),"capture mode outcome");
 stock_equal(c,rom);phases.finish();reads.finish();transactions.finish();
}
}
