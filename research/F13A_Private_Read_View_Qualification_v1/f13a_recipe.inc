// Called only by the accepted stock B25 sensor worker, no address input or guest writer.
static constexpr unsigned SELECTED_CELL=0xf13a,FIRST_STEP=1375100,LAST_STEP=1375105;
static constexpr u64 FIRST_TICK=18313652,LAST_TICK=18313780,RESTORE_TICK=18313792;
static constexpr unsigned RAW_STOCK=129,RAW_VIEW=130,BASE_Q=32933,VIEW_Q=33098;
static constexpr unsigned TARGET_CALL=132,NEXT_CALL=133,NEXT_TAIL=96;
static bool treatment=false,applied=false,restored=false,post_active=false,post_done=false;
static unsigned view_reads=0,post_mul_step=0;
static File *view_log=nullptr,*view_read_log=nullptr,*next_reads=nullptr,*next_steps=nullptr;
static constexpr const char* access_head="seq;tick;step;call_id;kind;pc;requested_addr;cpu_addr;old_raw;value_raw";
static constexpr const char* phase_head="sequence;call_id;tick_before;tick_after;step;requested_pc;pc;next_pc;product_before;d2_before;d3_before;cd_before;b6_before;r1a_before;r48_before;r20_before;r27_before;rw6e_before;sp_before;psw_before;product_after;d2_after;d3_after;cd_after;b6_after;r1a_after;r48_after;r20_after;r27_after;rw6e_after;sp_after;psw_after";
static bool images_same(const mcs96_device& c,const vector<u8>& rom,const vector<u8>& mask){
 return equal(rom.begin(),rom.end(),c.mem.begin()+32768)&&equal(mask.begin(),mask.end(),c.mem.begin()+8192);
}
static void event(const mcs96_device& c,unsigned n,const char* kind,unsigned from,unsigned to,unsigned span){
 view_log->line()<<dec<<TARGET_CALL<<';'<<kind<<';'<<c.cycles<<';'<<n<<';'<<hex<<c.PC<<';'<<SELECTED_CELL
    <<dec<<';'<<rfbyte(c,SELECTED_CELL)<<';'<<from<<';'<<to<<';'<<span<<";0;0\n";
}
static void before_fixed(mcs96_device& c,const vector<u8>& rom,const vector<u8>& mask,unsigned n){
 if(!treatment||applied)return;
 expect(c.cycles<=FIRST_TICK&&n<=FIRST_STEP,"fixed first target missed");
 if(c.cycles!=FIRST_TICK||n!=FIRST_STEP)return;
 expect(c.PC==0x3703&&sourcecall==TARGET_CALL&&tracked==TARGET_CALL&&active&&lookup_pending&&
     entered_tick==18311136&&dx==33&&dy==97&&d3==10&&b6==0&&descriptor==0x8228&&
     rfbyte(c,0xcd)==33&&rfbyte(c,0xd2)==97&&rfbyte(c,0xd3)==10&&
     (rfbyte(c,0xb6)&3)==0&&w(c,0x6e)==0xf8ce&&w(c,0x4c)==SELECTED_CELL&&
     w(c,0x48)==32768&&rfbyte(c,SELECTED_CELL)==RAW_STOCK&&images_same(c,rom,mask),
     "fixed natural F13A context");
 expect(!c.f13a_fixed_data_view,"prior view");
 c.f13a_fixed_data_view=applied=true;
 event(c,n,"APPLY_PRIVATE_DATA_READ_VIEW",RAW_STOCK,RAW_VIEW,1);
}
static void fixed_observed(u64 t,u16 pc,u16 requested,u16 resolved,u8 stock,u8 effective){
 expect(treatment&&applied&&!restored&&active&&tracked==TARGET_CALL&&sourcecall==TARGET_CALL&&
    requested==SELECTED_CELL&&resolved==SELECTED_CELL&&stock==RAW_STOCK&&effective==RAW_VIEW,
    "unexpected fixed-view address or context");
 bool first=view_reads==0&&pc==0x3703&&stepnum==FIRST_STEP&&t==FIRST_TICK&&accessseq==543;
 bool second=view_reads==1&&pc==0x3710&&stepnum==LAST_STEP&&t==LAST_TICK&&accessseq==570;
 expect(first||second,"fixed read PC/step/clock/ordinal not matched");
 view_read_log->line()<<dec<<++view_reads<<';'<<accessseq<<';'<<t<<';'<<stepnum<<';'<<TARGET_CALL
  <<';'<<hex<<pc<<';'<<requested<<';'<<resolved<<dec<<';'<<unsigned(stock)<<';'<<unsigned(effective)<<'\n';
}
static void after_fixed(mcs96_device& c,const vector<u8>& rom,const vector<u8>& mask,unsigned n,u16 pc){
 if(!c.f13a_fixed_data_view)return;
 expect(n<=LAST_STEP,"view escaped fixed read window");
 if(n==FIRST_STEP)expect(pc==0x3703&&c.PPC==pc&&c.PC==0x3706&&view_reads==1,"first actual native read");
 if(n==LAST_STEP){
   expect(pc==0x3710&&c.PPC==pc&&c.PC==0x3713&&view_reads==2&&c.cycles==RESTORE_TICK
          &&images_same(c,rom,mask),"second actual native read/restore scope");
   c.f13a_fixed_data_view=false;restored=true;
   event(c,n+1,"RESTORE_PRIVATE_DATA_READ_VIEW",RAW_VIEW,RAW_STOCK,0);
 }
}
