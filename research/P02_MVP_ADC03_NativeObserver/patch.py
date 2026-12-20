from pathlib import Path
import sys, hashlib
p=Path(sys.argv[1]); assert p.is_dir()
def replace(s,a,b):
    if s.count(a)!=1: raise ValueError(f'anchor {a[:100]} count={s.count(a)}')
    return s.replace(a,b)
def sha(b): return hashlib.sha256(b).hexdigest()
import json
pins=json.loads(Path(__file__).with_name('source_pins.json').read_text())
for f,h in pins.items():
    if sha((p/f).read_bytes())!=h: raise ValueError('source SHA mismatch '+f)
c=(p/'core58.inc').read_text()
c=replace(c,'void (*adc_observer)(u64,u16,u8,int,u16)=nullptr;', '''void (*adc_observer)(u64,u16,u8,int,u16)=nullptr;
// Passive host hook: t, PPC, event kind, address/command, value, auxiliary selector/WSR.
// No extra peripheral reads; all values are those already evaluated by the VM.
void (*adc_lifecycle)(u64,u16,const char*,u16,u16,int)=nullptr;
void adc_log(const char* k,u16 a,u16 v,int aux=0){if(adc_lifecycle)adc_lifecycle(cycles,PPC,k,a,v,aux);}
static bool adc_ram_watch(u16 a){return a==0x457c||a==0x457d||a==0x8c||a==0x8d;}
''')
c=replace(c,'adc_sample=(raw<<6)|(adcmd&7);','adc_sample=(raw<<6)|(adcmd&7);adc_log("sample",adcmd,raw,mux_sel);')
c=replace(c,'if(busy_at&&cycles>=busy_at){busy_at=0;adc_result|=8;}','if(busy_at&&cycles>=busy_at){busy_at=0;adc_result|=8;adc_log("busy",2,adc_result);}')
c=replace(c,'adc_result=adc_sample;pending_irq|=2;','adc_result=adc_sample;pending_irq|=2;adc_log("complete",2,adc_result);')
c=replace(c,'adc_result=0x7ff0;adc_deadline=0;','adc_result=0x7ff0;adc_deadline=0;adc_log("reset",2,adc_result);')
c=replace(c,'if(a==2||a==3)return adc_result>>(8*(a-2));','if(a==2||a==3){u8 v=adc_result>>(8*(a-2));adc_log("read_result",a,v,wsr);return v;}')
c=replace(c,'case 2:adc_result=(adc_result&0xff00)|v;return;','case 2:adc_result=(adc_result&0xff00)|v;adc_log("override_result",2,adc_result,wsr);return;')
c=replace(c,'case 3:adc_result=(adc_result&255)|(v<<8);return;','case 3:adc_result=(adc_result&255)|(v<<8);adc_log("override_result",3,adc_result,wsr);return;')
c=replace(c,'return a==0?0:mem[a];} u16 any_r16','if(adc_ram_watch(a))adc_log("ram_read",a,mem[a]);return a==0?0:mem[a];} u16 any_r16')
c=replace(c,'if(a && (a<0x2000 || (a>=0x4000 && a<0x8000))) mem[a]=v;} void any_w16','if(a && (a<0x2000 || (a>=0x4000 && a<0x8000))){mem[a]=v;if(adc_ram_watch(a))adc_log("ram_write",a,v);} } void any_w16')
b=(p/'bench_bounded.cpp').read_text()
b=replace(b,'static bounded::File adc_out,write_out;','''static bounded::File adc_out,write_out,life_out,ram_out,read_out;
static u64 life_seq=0;
static void life_record(u64 t,u16 p,const char* kind,u16 a,u16 v,int aux){
 char code=kind[0]=='r'?(kind[1]=='a'?(kind[4]=='r'?'r':'w'):kind[2]=='a'?'R':'Z'):kind[0]=='o'?'O':kind[0]=='s'?'S':kind[0]=='b'?'B':kind[0]=='c'?'C':'A';
 auto& out=(code=='r'||code=='w')?ram_out:(code=='R'?read_out:life_out);
 out<<dec<<++life_seq<<';'<<t<<';'<<hex<<p<<dec<<';'<<code<<';'<<hex<<a<<dec<<';'<<v<<';'<<aux<<'\\n';
}''')
b=replace(b,'c.device_reset();c.mux_enabled=false;', '''life_out.open(dir/"adc_lifecycle.csv");life_out<<"seq;cycle;pc;kind;address_hex;value;aux\\n";
 ram_out.open(dir/"adc_ram_access.csv");ram_out<<"seq;cycle;pc;kind;address_hex;value;aux\\n";
 read_out.open(dir/"adc_result_reads.csv");read_out<<"seq;cycle;pc;kind;address_hex;value;aux\\n";
 c.adc_lifecycle=life_record;
 c.device_reset();c.mux_enabled=false;''')
b=replace(b,'while(ev<events.size()&&events[ev].t<=d.cycles)apply_event(d,events[ev++]);','''while(ev<events.size()&&events[ev].t<=d.cycles){
   const auto& e=events[ev++];apply_event(d,e);
   if(e.kind=="ADC")life_record(d.cycles,d.PPC,"apply",e.id,e.v,int(e.t));
  }''')
b=replace(b,'&summary,&adc_out,&write_out})','&summary,&adc_out,&write_out,&life_out,&ram_out,&read_out})')
(p/'core58.inc').write_text(c);(p/'bench_bounded.cpp').write_text(b)
