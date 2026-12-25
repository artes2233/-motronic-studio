/* Эмулятор Intel 80C196KB/KC в объёме, нужном прошивке Siemens MS40.
   Такты приблизительные (по таблицам Intel для внутренних регистров и внешней 8-битной шины не точны). */
#include <stdint.h>
#include <string.h>
#include <stdlib.h>
typedef uint8_t u8;typedef uint16_t u16;typedef uint32_t u32;typedef uint64_t u64;
#define FZ 0x80
#define FN 0x40
#define FV 0x20
#define FT 0x10
#define FC_ 0x08
#define FI 0x02
#define FS 0x01
typedef struct{u16 pc;u8 pc_hi;} dummy_;
typedef struct{u8 cmd;u16 time;u8 used;} cam_t;
typedef struct{
  u8 mem[65536];            /* всё пространство: 0..FF регистры, ПЗУ выше rom_lo */
  u8 kind[65536];           /* 0 нет памяти, 1 ОЗУ, 2 ПЗУ, 3 почтовые ящики ведомых МК */
  u16 pc;u8 psw;            /* флаги Z N V VT C PSE I ST */
  u8 int_mask,int_pend,int_mask1,int_pend1,wsr;
  u64 st;                   /* такты состояний (1/6 мкс при 12 МГц) */
  u64 t1_base;u16 t1_last;
  u8 port0,port1,port2,p1out,p2out,ioc0,ioc1,ioc2,spcon,spstat,ios0,ios1,ios2,pwm,hsimode;
  u8 hso_cmd;cam_t cam[8];
  u16 hsi_t[8];u8 hsi_s[8];int hsi_n;
  u8 adcmd;u16 adc[8];u16 adres;u64 ad_done;int ad_busy;
  u8 sbuf_rx;u64 tx_done;int tx_busy;u8 tx_byte;
  int inhibit;int stop;u16 stop_pc;
  u64 wdt,wdt_max;u16 wdt_pc;int wdt_on;
  u64 instrs;
  u8 txq[2000000];u64 txt[2000000];int txn;
  /* журнал записей */
  int log_on;u16 log_lo,log_hi;u32 logn;u32 logcap;u16 *la;u8 *lv;u64 *lt;u16 *lp;
  /* журнал изменений выходов HSO */
  u32 hn;u8 hv[65536];u64 ht[65536];
  u32 badr,badw;u16 badra[64],badrpc[64],badwa[64],badwpc[64];
  u16 minsp;
  u8 *cov;                  /* 65536: исполнено */
  u8 *rd;                   /* 65536: прочитано как данные */
  u8 *wr;                   /* 65536: записано */
  u64 ints[16];
  u16 baud;int baud_hi;u64 tx_end;u8 echo,echo_ok;u64 rx_ov,rx_n;int slow;
  u16 alias;
} E;
E*emu_new(void){E*e=calloc(1,sizeof(E));e->cov=calloc(1,65536);e->rd=calloc(1,65536);e->wr=calloc(1,65536);
 e->logcap=4000000;e->la=malloc(2*e->logcap);e->lv=malloc(e->logcap);e->lt=malloc(8*e->logcap);e->lp=malloc(2*e->logcap);return e;}
void emu_free(E*e){free(e->cov);free(e->rd);free(e->wr);free(e->la);free(e->lv);free(e->lt);free(e->lp);free(e);}
u8*emu_mem(E*e){return e->mem;} u8*emu_kind(E*e){return e->kind;}
u8*emu_cov(E*e){return e->cov;} u8*emu_rd(E*e){return e->rd;} u8*emu_wr(E*e){return e->wr;}
void emu_reset(E*e){e->pc=0x2080;e->psw=0;e->int_mask=e->int_pend=e->int_mask1=e->int_pend1=e->wsr=0;
 e->ioc0=e->ioc1=e->ioc2=0;e->spcon=0x0b;e->spstat=0x08;e->ios0=e->ios1=e->ios2=0;memset(e->cam,0,sizeof e->cam);
 e->hsi_n=0;e->ad_busy=0;e->tx_busy=0;e->tx_end=0;e->baud=0;e->baud_hi=0;e->rx_n=0;e->t1_base=e->st;e->t1_last=0;e->stop=0;e->inhibit=0;e->wdt_on=0;e->wdt=e->st;e->minsp=0xffff;e->p1out=0xff;e->p2out=0xc1;}
static u16 t1(E*e){return (u16)((e->st-e->t1_base)>>3);}
static u16 cur;           /* адрес текущей команды */
static u8 sfr_r(E*e,u8 a){
 if(e->wsr==15){switch(a){case 0x15:return e->ioc0;case 0x16:return e->ioc1;case 0x17:return e->pwm;case 0x11:return e->spcon;case 3:return e->hsimode;case 6:return e->hso_cmd;case 0xb:return e->ioc2;case 7:return e->tx_byte;case 0xc:case 0xd:return 0;}}
 switch(a){
 case 0:case 1:return 0;
 case 2:return (e->adres&0xc0)|(e->ad_busy?8:0)|(e->adcmd&7);
 case 3:return e->adres>>8;
 case 4:return e->hsi_n?e->hsi_t[0]:0;
 case 5:{u8 v=e->hsi_n?e->hsi_t[0]>>8:0;if(e->hsi_n){memmove(e->hsi_t,e->hsi_t+1,14);memmove(e->hsi_s,e->hsi_s+1,7);e->hsi_n--;}
   if(e->hsi_n)e->int_pend|=4;return v;}
 case 6:return e->hsi_n?e->hsi_s[0]:0;
 case 7:e->rx_n=0;return e->sbuf_rx;
 case 8:return e->int_mask;case 9:return e->int_pend;
 case 0xa:return t1(e);case 0xb:return t1(e)>>8;
 case 0xc:case 0xd:return 0;
 case 0xe:return e->port0;case 0xf:return e->p1out&e->port1;
 case 0x10:return (e->p2out&0x21)|(e->port2&0xde&~0x20)|(e->p2out&0x80&e->port2);
 case 0x11:{u8 v=e->spstat;e->spstat&=~0xe4;e->spstat&=~0x40;return v;}   /* чтение снимает RI/TI/ошибки */
 case 0x12:return e->int_pend1;case 0x13:return e->int_mask1;case 0x14:return e->wsr;
 case 0x15:return e->ios0;
 case 0x16:{u8 v=(e->ios1&0x3f)|(e->hsi_n>=6?0x40:0)|(e->hsi_n?0x80:0);e->ios1=0;return v;}
 case 0x17:{u8 v=e->ios2;e->ios2=0;return v;}
 case 0x18:case 0x19:return e->mem[a];}
 return e->mem[a];}
static void hso_pin(E*e,int ch,int set){u8 o=e->ios0;if(ch<6){if(set)e->ios0|=1<<ch;else e->ios0&=~(1<<ch);}
 else if(ch==6){if(set)e->ios0|=3;else e->ios0&=~3;}else if(ch==7){if(set)e->ios0|=12;else e->ios0&=~12;}
 if(o!=e->ios0&&e->hn<65536){e->hv[e->hn]=e->ios0;e->ht[e->hn++]=e->st;}}
static void sfr_w(E*e,u8 a,u8 v){
 if(e->wsr==15){switch(a){case 0x15:{u8 o=e->ios0;e->ios0=(o&0xc0)|(v&0x3f);if(o!=e->ios0&&e->hn<65536){e->hv[e->hn]=e->ios0;e->ht[e->hn++]=e->st;}}return;
   case 0x16:e->ios1=v;return;case 0x17:e->ios2=v;return;case 0xa:case 0xb:return;case 0x14:e->wsr=v;return;case 2:e->adres=(e->adres&0xff00)|v;return;case 3:e->adres=(e->adres&0xff)|v<<8;return;}}
 switch(a){
 case 0:case 1:return;
 case 2:e->adcmd=v;if(v&8){e->ad_busy=1;e->ad_done=e->st+158;}return;
 case 3:e->hsimode=v;return;
 case 4:e->mem[4]=v;return;
 case 5:{e->mem[5]=v;int i;for(i=0;i<8;i++)if(!e->cam[i].used){e->cam[i].used=1;e->cam[i].cmd=e->hso_cmd;e->cam[i].time=e->mem[4]|v<<8;break;}return;}
 case 6:e->hso_cmd=v;return;
 case 7:{u32 bit=((e->baud&0x7fff)+1)*8,d=(e->spcon&3)==1?10:11;u64 b=e->st<e->tx_end?e->tx_end:e->st;   /* второй байт ждёт конца первого */
   e->tx_byte=v;e->tx_busy=1;e->tx_end=b+(u64)d*bit;e->tx_done=e->tx_end-bit;e->echo_ok=e->echo&&(e->spcon&8);   /* TI в начале стоп-бита */
   if(e->txn<2000000){e->txq[e->txn]=v;e->txt[e->txn++]=b;}return;}
 case 8:e->int_mask=v;return;case 9:e->int_pend=v;return;
 case 0xa:if(v==0x1e)e->mem[0xa]=1;else if(v==0xe1&&e->mem[0xa]==1){u64 d=e->st-e->wdt;if(e->wdt_on&&d>e->wdt_max){e->wdt_max=d;e->wdt_pc=cur;}e->wdt=e->st;e->wdt_on=1;e->mem[0xa]=0;}return;
 case 0xb:e->ioc2=v;if(v&0x80)memset(e->cam,0,sizeof e->cam);return;
 case 0xe:if(e->baud_hi)e->baud=(e->baud&0xff)|v<<8;else e->baud=(e->baud&0xff00)|v;e->baud_hi^=1;return;   /* BAUD: сначала младший байт */
 case 0xc:case 0xd:return;
 case 0xf:e->p1out=v;return;case 0x10:e->p2out=v;return;
 case 0x11:e->spcon=v&0x1f;if(!(v&8))e->echo_ok=0;return;
 case 0x12:e->int_pend1=v;return;case 0x13:e->int_mask1=v;return;case 0x14:e->wsr=v;return;
 case 0x15:e->ioc0=v;return;case 0x16:e->ioc1=v;return;case 0x17:e->pwm=v;return;
 case 0x18:case 0x19:e->mem[a]=v;if(a==0x19){u16 s=e->mem[0x18]|v<<8;if(s<e->minsp)e->minsp=s;}return;}
 e->mem[a]=v;}
static u8 r8(E*e,u16 a){
 if(e->alias&&a>=0x200&&a<0x2000&&e->kind[a]==1)a&=~e->alias;
 if(a<0x1a)return sfr_r(e,a);
 e->rd[a]=1;
 if(a>=0x100&&a<0x200){u16 b=a&0x80;u8 l=a&0x7f;
  if(l>=4&&l<8){u16 s=0x100+b;const u8*p=e->mem+s;if((b&&p[0]==0x18&&p[1]==0x24&&p[2]==0x42&&p[3]==0x81)||(!b&&p[0]==0x81&&p[1]==0x42&&p[2]==0x24&&p[3]==0x18))return ~e->mem[a-4];}}
 if(a>=0x100&&!e->kind[a]){if(e->badr<64){e->badra[e->badr]=a;e->badrpc[e->badr]=cur;}e->badr++;return 0xff;}
 return e->mem[a];}
static void w8(E*e,u16 a,u8 v){
 if(e->alias&&a>=0x200&&a<0x2000&&e->kind[a]==1)a&=~e->alias;
 if(a<0x1a){if(e->log_on&&a>=e->log_lo&&a<=e->log_hi&&e->logn<e->logcap){u32 n=e->logn++;e->la[n]=a;e->lv[n]=v;e->lt[n]=e->st;e->lp[n]=cur;}sfr_w(e,a,v);return;}
 e->wr[a]=1;
 if(e->log_on&&a>=e->log_lo&&a<=e->log_hi&&e->logn<e->logcap){u32 n=e->logn++;e->la[n]=a;e->lv[n]=v;e->lt[n]=e->st;e->lp[n]=cur;}
 if(a>=0x100&&e->kind[a]!=1&&e->kind[a]!=3){if(e->badw<64){e->badwa[e->badw]=a;e->badwpc[e->badw]=cur;}e->badw++;return;}
 e->mem[a]=v;}
static u16 r16(E*e,u16 a){a&=0xfffe;if(a==4){u16 l=r8(e,4);return l|r8(e,5)<<8;}if(a==0xa&&e->wsr!=15)return t1(e);u16 l=r8(e,a);return l|r8(e,a+1)<<8;}
static void w16(E*e,u16 a,u16 v){a&=0xfffe;w8(e,a,v);w8(e,a+1,v>>8);}
static u32 r32(E*e,u16 a){return r16(e,a)|(u32)r16(e,a+2)<<16;}
static void w32(E*e,u16 a,u32 v){w16(e,a,v);w16(e,a+2,v>>16);}
static void push(E*e,u16 v){u16 s=(e->mem[0x18]|e->mem[0x19]<<8)-2;e->mem[0x18]=s;e->mem[0x19]=s>>8;if(s<e->minsp)e->minsp=s;w16(e,s,v);}
static u16 pop(E*e){u16 s=e->mem[0x18]|e->mem[0x19]<<8;u16 v=r16(e,s);s+=2;e->mem[0x18]=s;e->mem[0x19]=s>>8;return v;}
#define SETF(c,m) do{if(c)e->psw|=(m);else e->psw&=~(m);}while(0)
static u16 add16(E*e,u16 a,u16 b,int c,int keepz){u32 r=(u32)a+b+c;u16 q=r;int v=(~(a^b)&(a^q))>>15&1;
 int z=q==0;if(keepz)z=z&&(e->psw&FZ);SETF(z,FZ);SETF(((q>>15)&1)^v,FN);SETF(v,FV);if(v)e->psw|=FT;SETF(r>>16,FC_);return q;}
static u8 add8(E*e,u8 a,u8 b,int c,int keepz){u32 r=(u32)a+b+c;u8 q=r;int v=((~(a^b)&(a^q))>>7)&1;
 int z=q==0;if(keepz)z=z&&(e->psw&FZ);SETF(z,FZ);SETF(((q>>7)&1)^v,FN);SETF(v,FV);if(v)e->psw|=FT;SETF(r>>8,FC_);return q;}
#define sub16(e,a,b) add16(e,a,(u16)~(b),1,0)
#define sub8(e,a,b) add8(e,a,(u8)~(b),1,0)
static void log16(E*e,u16 q){SETF(q==0,FZ);SETF(q>>15,FN);e->psw&=~(FV|FC_);}
static void log8(E*e,u8 q){SETF(q==0,FZ);SETF(q>>7,FN);e->psw&=~(FV|FC_);}
static int cond(E*e,int c){int z=!!(e->psw&FZ),n=!!(e->psw&FN),cc=!!(e->psw&FC_);int r=0;
 switch(c&7){case 0:r=!(e->psw&FS);break;case 1:r=!cc||z;break;case 2:r=!n&&!z;break;case 3:r=!cc;break;
 case 4:r=!(e->psw&FT);if((c&15)==4||(c&15)==12)e->psw&=~FT;break;case 5:r=!(e->psw&FV);break;case 6:r=!n;break;case 7:r=!z;break;}
 return c&8?!r:r;}
static u8 F(E*e,u16*p){return e->mem[(*p)++];}
static void irq(E*e){static const u16 vec[16]={0x2000,0x2002,0x2004,0x2006,0x2008,0x200a,0x200c,0x200e,0x2030,0x2032,0x2034,0x2036,0x2038,0x203a,0x203c,0x203e};
 if(e->inhibit){e->inhibit=0;return;}
 if(!(e->psw&FI))return;
 u16 p=(e->int_pend&e->int_mask)|(e->int_pend1&e->int_mask1)<<8;if(!p)return;
 int i;for(i=15;i>=0;i--)if(p>>i&1)break;
 if(i<8)e->int_pend&=~(1<<i);else e->int_pend1&=~(1<<(i-8));
 e->ints[i]++;push(e,e->pc);e->pc=e->mem[vec[i]]|e->mem[vec[i]+1]<<8;e->st+=16;e->inhibit=1;}
static void rxb(E*e,u8 v,int fe){if(e->rx_n)e->rx_ov++;e->rx_n=1;e->sbuf_rx=v;e->spstat=(e->spstat&~0x10)|0x40|(fe?0x10:0);e->int_pend1|=2;e->int_pend|=0x40;}
static void periph(E*e){
 u16 t=t1(e);
 if(t!=e->t1_last){u16 d=t-e->t1_last;
  if(t<e->t1_last){e->ios1|=0x20;if(e->ioc1&4)e->int_pend|=1;}
  int i;for(i=0;i<8;i++){cam_t*c=&e->cam[i];if(!c->used)continue;if((u16)(t-c->time)<d&&!(c->cmd&0x40)){
    int ch=c->cmd&15;c->used=(c->cmd&0x80)&&(e->ioc2&0x40)?1:0;
    if(ch<8){hso_pin(e,ch,c->cmd>>5&1);if(c->cmd&0x10)e->int_pend|=8;e->ios2|=1<<(ch<6?ch:ch-6);}
    else if(ch<12){e->ios1|=1<<(ch-8);if(c->cmd&0x10)e->int_pend|=0x20;}
    else if(ch==15){e->adcmd|=8;e->ad_busy=1;e->ad_done=e->st+158;}}}
  e->t1_last=t;}
 if(e->ad_busy&&e->st>=e->ad_done){e->ad_busy=0;e->adres=e->adc[e->adcmd&7]<<6;e->int_pend|=2;}
 if(e->tx_busy&&e->st>=e->tx_done){e->tx_busy=0;e->spstat|=0x28;e->int_pend1|=1;e->int_pend|=0x40;if(e->echo_ok){rxb(e,e->tx_byte,0);e->echo_ok=0;}}
}
int emu_rx(E*e,u8 v){if(!(e->spcon&8))return 0;rxb(e,v,0);return 1;}
/* байт с линии на скорости div (BAUD без старшего бита): чужая скорость даёт мусор с ошибкой стоп-бита */
int emu_rxd(E*e,u8 v,int div,int fe){if(!(e->spcon&8))return 0;int m=(e->baud&0x7fff)+1,d=div+1;if(abs(m-d)*100>3*m){v^=0x5a;fe=1;}rxb(e,v,fe);return 1;}
void emu_echo(E*e,int v){e->echo=v;} int emu_baud(E*e){return e->baud;} u64 emu_txend(E*e){return e->tx_end;} u64 emu_rxov(E*e){return e->rx_ov;}
void emu_hsi(E*e,u8 s){if(e->hsi_n<8){e->hsi_t[e->hsi_n]=t1(e);e->hsi_s[e->hsi_n++]=s;if(e->hsi_n==1)e->int_pend|=4;}}
void emu_extint(E*e){e->int_pend|=0x80;}
static void step(E*e){
 u16 a0=e->pc,p=a0;cur=a0;e->cov[a0]=1;int sg=0;int cy=4;u8 o=F(e,&p);
 if(o==0xfe){sg=1;o=F(e,&p);}
 e->instrs++;
 if(o>=0x20&&o<0x30){int r=(o&7)<<8|F(e,&p);if(r>1023)r-=2048;if(o&8){push(e,p);cy=11;}else cy=7;e->pc=p+r;goto end;}
 if(o>=0x30&&o<0x40){u8 b=F(e,&p);int d=(int8_t)F(e,&p);int v=r8(e,b)>>(o&7)&1;cy=5;if(v==(o>>3&1)){p+=d;cy=9;}e->pc=p;goto end;}
 if(o>=0xd0&&o<0xe0){int d=(int8_t)F(e,&p);cy=4;if(cond(e,o&15)){p+=d;cy=8;}e->pc=p;goto end;}
 if(o>=0x40&&o<0xd0){
  /* адресация */
  int g=o>>2;int three=o<0x60;int bytes;
  if(o<0x80)bytes=(o>>4)&1;else if(o<0xa0)bytes=(o>>4)&1;else if(o<0xc0)bytes=(o>>4)&1||(o&0xfc)==0xac;else bytes=(o&0xfc)==0xc4;
  if(o==0xc1||o==0xcd){u8 c=F(e,&p),d=F(e,&p);u16 n=r16(e,c);u16 s=r16(e,d),t=r16(e,d+2);cy=6;
    while(n){w16(e,t,r16(e,s));s+=2;t+=2;n--;cy+=o==0xc1?8:8;}w16(e,d,s);w16(e,d+2,t);e->pc=p;goto end;}
  if(o==0xc5){u8 s=F(e,&p),d=F(e,&p);u32 x=r32(e,d),y=r32(e,s);u64 r=(u64)x+(u32)~y+1;u32 q=r;int v=(((x^y)&(x^q))>>31)&1;SETF(q==0,FZ);SETF((q>>31)^v,FN);SETF(v,FV);if(v)e->psw|=FT;SETF(r>>32&1,FC_);cy=7;e->pc=p;goto end;}
  int md=o&3;u16 ea=0;u16 imm=0;int isimm=0;
  int st=o>=0xc0&&o<0xc8;int pp=o>=0xcc;
  if(md==0){ea=F(e,&p);cy=4;}
  else if(md==1){isimm=1;imm=F(e,&p);if(!bytes)imm|=F(e,&p)<<8;cy=bytes?4:5;}
  else if(md==2){u8 r=F(e,&p);ea=r16(e,r&0xfe);if(r&1)w16(e,r&0xfe,ea+(bytes?1:2));cy=r&1?9:8;}
  else{u8 r=F(e,&p);u16 off;if(r&1){off=F(e,&p);off|=F(e,&p)<<8;cy=9;}else{off=(int8_t)F(e,&p);cy=8;}ea=off+r16(e,r&0xfe);}
  if(o>=0xc8){if(o<0xcc){push(e,isimm?imm:r16(e,ea));cy+=3;}else{u16 v=pop(e);w16(e,ea,v);cy+=4;}(void)pp;e->pc=p;goto end;}
  if(st){u8 r=F(e,&p);if(bytes)w8(e,ea,r8(e,r));else w16(e,ea,r16(e,r));e->pc=p;goto end;}
  u16 s;if(isimm)s=imm;else s=bytes?r8(e,ea):r16(e,ea);
  u8 r1=0,rd;if(three){r1=F(e,&p);}rd=F(e,&p);if(!three)r1=rd;
  int k=three?(g&3)|((o>>4&1)<<2):0;(void)k;
  switch(three?(o&0xfc)+0x20:(o&0xfc)){
  case 0x60:{u16 q=r16(e,r1)&s;log16(e,q);w16(e,rd,q);break;}
  case 0x64:w16(e,rd,add16(e,r16(e,r1),s,0,0));break;
  case 0x68:w16(e,rd,sub16(e,r16(e,r1),s));break;
  case 0x6c:{u32 q=sg?(u32)((int32_t)(int16_t)r16(e,r1)*(int16_t)s):(u32)r16(e,r1)*s;w32(e,rd,q);cy+=10;break;}
  case 0x70:{u8 q=r8(e,r1)&s;log8(e,q);w8(e,rd,q);break;}
  case 0x74:w8(e,rd,add8(e,r8(e,r1),s,0,0));break;
  case 0x78:w8(e,rd,sub8(e,r8(e,r1),s));break;
  case 0x7c:{u16 q=sg?(u16)((int8_t)r8(e,r1)*(int8_t)s):(u16)(r8(e,r1)*(u8)s);w16(e,rd,q);cy+=6;break;}
  case 0x80:{u16 q=r16(e,rd)|s;log16(e,q);w16(e,rd,q);break;}
  case 0x84:{u16 q=r16(e,rd)^s;log16(e,q);w16(e,rd,q);break;}
  case 0x88:sub16(e,r16(e,rd),s);break;
  case 0x8c:{u32 n=r32(e,rd);cy+=20;if(sg){if(!s){SETF(1,FV|FT);break;}int32_t q=(int32_t)((int64_t)(int32_t)n/(int16_t)s),m=(int32_t)((int64_t)(int32_t)n%(int16_t)s);SETF(q>32767||q<-32767,FV);if(e->psw&FV)e->psw|=FT;w16(e,rd,q);w16(e,rd+2,m);}
     else{if(!s){SETF(1,FV|FT);w16(e,rd,0xffff);break;}u32 q=n/s,m=n%s;SETF(q>0xffff,FV);if(e->psw&FV)e->psw|=FT;w16(e,rd,q);w16(e,rd+2,m);}break;}
  case 0x90:{u8 q=r8(e,rd)|s;log8(e,q);w8(e,rd,q);break;}
  case 0x94:{u8 q=r8(e,rd)^s;log8(e,q);w8(e,rd,q);break;}
  case 0x98:sub8(e,r8(e,rd),s);break;
  case 0x9c:{u16 n=r16(e,rd);cy+=12;if(sg){if(!(u8)s){SETF(1,FV|FT);break;}int q=(int16_t)n/(int8_t)s,m=(int16_t)n%(int8_t)s;SETF(q>127||q<-127,FV);if(e->psw&FV)e->psw|=FT;w8(e,rd,q);w8(e,rd+1,m);}
     else{if(!(u8)s){SETF(1,FV|FT);w8(e,rd,0xff);break;}u16 q=n/(u8)s,m=n%(u8)s;SETF(q>255,FV);if(e->psw&FV)e->psw|=FT;w8(e,rd,q);w8(e,rd+1,m);}break;}
  case 0xa0:w16(e,rd,s);break;
  case 0xa4:w16(e,rd,add16(e,r16(e,rd),s,!!(e->psw&FC_),1));break;
  case 0xa8:w16(e,rd,add16(e,r16(e,rd),~s,!!(e->psw&FC_),1));break;
  case 0xac:w16(e,rd,s&0xff);break;
  case 0xb0:w8(e,rd,s);break;
  case 0xb4:w8(e,rd,add8(e,r8(e,rd),s,!!(e->psw&FC_),1));break;
  case 0xb8:w8(e,rd,add8(e,r8(e,rd),~s,!!(e->psw&FC_),1));break;
  case 0xbc:w16(e,rd,(int16_t)(int8_t)s);break;}
  if(three)cy++;
  e->pc=p;goto end;}
 switch(o){
 case 0:F(e,&p);break;
 case 1:w16(e,F(e,&p),0);e->psw=(e->psw&~(FN|FV|FC_))|FZ;break;
 case 0x11:w8(e,F(e,&p),0);e->psw=(e->psw&~(FN|FV|FC_))|FZ;break;
 case 2:{u8 r=F(e,&p);u16 q=~r16(e,r);log16(e,q);w16(e,r,q);break;}
 case 0x12:{u8 r=F(e,&p);u8 q=~r8(e,r);log8(e,q);w8(e,r,q);break;}
 case 3:{u8 r=F(e,&p);w16(e,r,sub16(e,0,r16(e,r)));break;}
 case 0x13:{u8 r=F(e,&p);w8(e,r,sub8(e,0,r8(e,r)));break;}
 case 5:{u8 r=F(e,&p);w16(e,r,sub16(e,r16(e,r),1));break;}
 case 0x15:{u8 r=F(e,&p);w8(e,r,sub8(e,r8(e,r),1));break;}
 case 7:{u8 r=F(e,&p);w16(e,r,add16(e,r16(e,r),1,0,0));break;}
 case 0x17:{u8 r=F(e,&p);w8(e,r,add8(e,r8(e,r),1,0,0));break;}
 case 6:{u8 r=F(e,&p);u16 q=r16(e,r);w16(e,r+2,q>>15?0xffff:0);log16(e,q);break;}
 case 0x16:{u8 r=F(e,&p);u8 q=r8(e,r);w8(e,r+1,q>>7?0xff:0);log8(e,q);break;}
 case 4:{u8 s=F(e,&p),d=F(e,&p);u16 x=r16(e,s),y=r16(e,d);w16(e,s,y);w16(e,d,x);cy=5;break;}
 case 0x14:{u8 s=F(e,&p),d=F(e,&p);u8 x=r8(e,s),y=r8(e,d);w8(e,s,y);w8(e,d,x);cy=5;break;}
 case 0x0b:case 0x1b:{u8 b=F(e,&p);u16 off;if(b&1){off=F(e,&p);off|=F(e,&p)<<8;}else off=(int8_t)F(e,&p);u16 ea=off+r16(e,b&0xfe);u8 d=F(e,&p);cy=10;
   if(o==0x0b){u16 x=r16(e,ea),y=r16(e,d);w16(e,ea,y);w16(e,d,x);}else{u8 x=r8(e,ea),y=r8(e,d);w8(e,ea,y);w8(e,d,x);}break;}
 case 0x0f:{u8 c=F(e,&p),d=F(e,&p);u32 v=r32(e,d);int n=0;while(n<31&&!(v>>31)){v<<=1;n++;}w32(e,d,v);w8(e,c,n);SETF(v==0,FZ);SETF(v>>31,FN);e->psw&=~FC_;cy=11+n;break;}
 case 8:case 9:case 0xa:case 0xc:case 0xd:case 0xe:case 0x18:case 0x19:case 0x1a:{
   u8 c=F(e,&p),d=F(e,&p);int n=c<16?c:r8(e,c)&31;int w=(o&0xf0)?8:(o&4)?32:16;u32 mask=w==32?0xffffffffu:(1u<<w)-1;
   u32 v=w==8?r8(e,d):w==16?r16(e,d):r32(e,d);u32 q=v;int op=(o&15)&3;int c_=0,s_=0,ov=0;int i;
   for(i=0;i<n;i++){if(op==1){c_=q>>(w-1)&1;u32 z=(q<<1)&mask;if((z^q)>>(w-1)&1)ov=1;q=z;}
     else{s_|=c_;c_=q&1;u32 top=op==2?q&(1u<<(w-1)):0;q=(q>>1)|top;}}
   if(op==1){SETF(ov,FV);if(ov)e->psw|=FT;}else{SETF(s_,FS);e->psw&=~FV;}
   SETF(c_,FC_);SETF(q==0,FZ);SETF(q>>(w-1)&1,FN);
   if(w==8)w8(e,d,q);else if(w==16)w16(e,d,q);else w32(e,d,q);cy=(w==32?7:6)+n;break;}
 case 0xe0:{u8 r=F(e,&p);int d=(int8_t)F(e,&p);u8 q=r8(e,r)-1;w8(e,r,q);cy=5;if(q){p+=d;cy=9;}break;}
 case 0xe1:{u8 r=F(e,&p);int d=(int8_t)F(e,&p);u16 q=r16(e,r)-1;w16(e,r,q);cy=5;if(q){p+=d;cy=9;}break;}
 case 0xe2:{u8 i=F(e,&p),m=F(e,&p),t=F(e,&p);u16 x=r16(e,t)+2*(r8(e,r16(e,i))&m);p=r16(e,x);cy=15;break;}
 case 0xe3:p=r16(e,F(e,&p)&0xfe);cy=7;break;
 case 0xe7:case 0xef:{u16 d=F(e,&p);d|=F(e,&p)<<8;if(o==0xef){push(e,p);cy=11;}else cy=7;p+=d;break;}
 case 0xf0:p=pop(e);cy=11;break;
 case 0xf2:{push(e,(u16)e->psw<<8|e->int_mask);e->psw=0;e->int_mask=0;e->inhibit=1;cy=6;break;}
 case 0xf3:{u16 v=pop(e);e->psw=v>>8;e->int_mask=v;e->inhibit=1;cy=7;break;}
 case 0xf4:{push(e,(u16)e->psw<<8|e->int_mask);e->psw=0;e->int_mask=0;push(e,(u16)e->wsr<<8|e->int_mask1);e->int_mask1=0;e->inhibit=1;cy=12;break;}
 case 0xf5:{u16 v=pop(e);e->wsr=v>>8;e->int_mask1=v;v=pop(e);e->psw=v>>8;e->int_mask=v;e->inhibit=1;cy=12;break;}
 case 0xf6:F(e,&p);break;
 case 0xf8:e->psw&=~FC_;cy=2;break;case 0xf9:e->psw|=FC_;cy=2;break;
 case 0xfa:e->psw&=~FI;cy=2;e->inhibit=1;break;case 0xfb:e->psw|=FI;cy=2;e->inhibit=1;break;
 case 0xfc:e->psw&=~FT;cy=2;break;case 0xfd:cy=2;break;
 default:e->stop=2;e->stop_pc=a0;return;}
 e->pc=p;
end:
 e->st+=e->slow?(cy*e->slow+50)/100:cy;
 if(e->pc<0x100||(e->pc>=0x100&&!e->kind[e->pc])){e->stop=3;e->stop_pc=a0;}
 if(e->pc==a0&&!(e->psw&FI)&&o>=0x20&&o<0x28){e->stop=4;e->stop_pc=a0;}
}
/* выполнять до момента until (в тактах) или до адреса bp (0 = нет); 0=время, 1=bp, >1=останов */
int emu_run(E*e,u64 until,int bp){while(e->st<until){if(e->stop)return e->stop;periph(e);irq(e);step(e);if(bp&&e->pc==bp)return 1;}return e->stop;}
u64 emu_now(E*e){return e->st;} int emu_pc(E*e){return e->pc;} void emu_setpc(E*e,int p){e->pc=p;}
int emu_stop_pc(E*e){return e->stop_pc;}
void emu_adc(E*e,int c,int v){e->adc[c&7]=v;} void emu_port2(E*e,int v){e->port2=v;} void emu_port0(E*e,int v){e->port0=v;} void emu_port1(E*e,int v){e->port1=v;}
int emu_txn(E*e){return e->txn;} int emu_txb(E*e,int i){return e->txq[i];} u64 emu_txt(E*e,int i){return e->txt[i];} void emu_txclr(E*e){e->txn=0;}
int emu_txbusy(E*e){return e->tx_busy;}
void emu_log(E*e,int on,int lo,int hi){e->log_on=on;e->log_lo=lo;e->log_hi=hi;} u32 emu_logn(E*e){return e->logn;} void emu_logclr(E*e){e->logn=0;}
u16*emu_la(E*e){return e->la;}u8*emu_lv(E*e){return e->lv;}u64*emu_lt(E*e){return e->lt;}u16*emu_lp(E*e){return e->lp;}
u64 emu_wdt(E*e){return e->wdt_max;} int emu_wdtpc(E*e){return e->wdt_pc;} int emu_minsp(E*e){return e->minsp;}
u32 emu_badr(E*e){return e->badr;}u32 emu_badw(E*e){return e->badw;}
int emu_badra(E*e,int i){return e->badra[i]|e->badrpc[i]<<16;}int emu_badwa(E*e,int i){return e->badwa[i]|e->badwpc[i]<<16;}
u64 emu_ints(E*e,int i){return e->ints[i];} int emu_spcon(E*e){return e->spcon;} u64 emu_instrs(E*e){return e->instrs;}
void emu_badclr(E*e){e->badr=e->badw=0;}
u32 emu_hn(E*e){return e->hn;}u8*emu_hv(E*e){return e->hv;}u64*emu_ht(E*e){return e->ht;}void emu_hclr(E*e){e->hn=0;}
int emu_psw(E*e){return e->psw<<8|e->int_mask;}int emu_mask1(E*e){return e->int_mask1;}
void emu_slow(E*e,int v){e->slow=v;}   /* такты команд в процентах от таблицы: запас на 8-битную шину */
void emu_alias(E*e,int m){e->alias=m;}
