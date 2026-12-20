// Instrument original read only. No influence on external client logic or payload.
static std::ofstream qualified_log;
static uint32_t qualified_seq=0;
static constexpr size_t QBUFSIZE=65536;
static char qualified_buf[QBUFSIZE];
static size_t qpos=0;
static void qualified_flush(){if(qpos){qualified_log.write(qualified_buf,qpos);qpos=0;}}
static void qualified(u64 t,u16 pc,u16 a,u8 v){
 if(qpos+17>QBUFSIZE)qualified_flush();
 char* out=qualified_buf+qpos;
 ++qualified_seq;assert(qualified_seq);
 for(unsigned i=0;i<4;++i)out[i]=char(qualified_seq>>(i*8));
 for(unsigned i=0;i<8;++i)out[4+i]=char(t>>(i*8));
 out[12]=char(pc);out[13]=char(pc>>8);out[14]=char(a);out[15]=char(a>>8);out[16]=char(v);
 qpos+=17;
}
static std::ofstream native_log,port_log,a7_log,adc_log,publish_log;
static void ram_observe(u64 t,u16 pc,u16 a,u8 v,bool wr){
 if(wr && a>=0x4000&&a<0x6000)qualified(t,pc,a,v);
 if(wr && pc==0xdae4)publish_log<<std::dec<<t<<';'<<std::hex<<a<<';'<<std::dec<<unsigned(v)<<'\n';
 if(wr && a==0x1000)port_log<<std::dec<<t<<';'<<std::hex<<pc<<';'<<unsigned(v)<<'\n';
 if(wr && a==0xa7)a7_log<<std::dec<<t<<';'<<std::hex<<pc<<';'<<unsigned(v)<<'\n';
 if(wr && ((a==2&&pc==0x2b83)||(a>=0x6080&&a<=0x6780&&(a&255)==0x80&&pc==0x2b7d)))adc_log<<std::dec<<t<<';'<<std::hex<<pc<<';'<<a<<';'<<unsigned(v)<<'\n';
 if(!wr && pc==0x2d5a)native_log<<std::dec<<t<<';'<<std::hex<<a<<';'<<unsigned(v)<<'\n';
}
static void seed_observe(u64 t,u16 a,u8 v){}

static std::ofstream mux_log,conversion_log;
static void mux_observe(u64 t,u16 pc,u16 a,u8 v){mux_log<<std::dec<<t<<';'<<std::hex<<pc<<';'<<a<<';'<<unsigned(v)<<'\n';}
static void conv_observe(u64 t,u16 pc,u8 cmd,int sel,u16 raw){conversion_log<<std::dec<<t<<';'<<std::hex<<pc<<';'<<unsigned(cmd)<<';'<<std::dec<<sel<<';'<<raw<<'\n';}
