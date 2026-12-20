#!/usr/bin/env python3
from pathlib import Path
import sys
d=Path(sys.argv[1]);d.mkdir(exist_ok=False)
s=Path('tau_cap127_idle_high_1711/main.cpp').read_text()
h=Path('p05_tau/package/src/core58.inc').read_text()
def replace_once(s,a,b):
 if s.count(a)!=1:raise ValueError(a)
 return s.replace(a,b)
h=replace_once(h,'void (*observer)(u64,u16,u16,u8,bool)=nullptr;','void (*observer)(u64,u16,u16,u8,bool)=nullptr;\nvoid (*f8_data_observer)(u64,u16,u16,u8)=nullptr;')
h=replace_once(h,'u8 any_r8(u16 a){','u8 any_r8(u16 a){\n if(f8_data_observer&&a>=0xf8ca&&a<=0xf8cd)f8_data_observer(cycles,PPC,a,mem[a]);')
(d/'core58.inc').write_text(h)
def patch(a,b):
 global s
 s=replace_once(s,a,b)
patch('static ofstream bus,serial;', '''static ofstream bus,serial,f8reads;
static void f8observe(u64 t,u16 pc,u16 a,u8 v){
 if(pc>=0x3600&&pc<0x3a00)f8reads<<dec<<t<<';'<<hex<<pc<<';'<<a<<dec<<';'<<unsigned(v)<<'\\n';
}''')
patch('  unsigned samples=0,generation=1;', '''  constexpr unsigned CELL=0xf8cc, OLD=53, NEW=55;
  // The mailbox producer can only see external completed-reply count, not CPU state.
  // The worker accepts one fixed logical calibration, no arbitrary address or KW71 writes.
  struct Mail {unsigned id=0,from=0,to=0;u64 requested=0,deadline=0;};
  Mail mail;unsigned issued=0,handled=0;
  const bool edit=std::getenv("F8C4_EDIT")!=nullptr;
  if(rom.size()!=32768||bank||c.mem[CELL]!=OLD||c.mem[0x82ca]!=0xc6||c.mem[0xf994]!=0xc4||c.mem[0xf995]!=0xf8)
   throw runtime_error("invalid fixed profile");
  f8reads.open(dir/"f8c4_reads.csv");f8reads<<"cycle;pc;address;byte\\n";c.f8_data_observer=f8observe;
  std::ofstream f8(dir/"f8c4_native.csv"),mail_log(dir/"f8c4_mailbox.csv");
  f8<<"cycle;point;epoch;snapshots;next;axis;base;descriptor;r48;r50;r52;r54;gain;repeat;post4526;post4528;post46ce;byteF8CC\\n";
  mail_log<<"event;id;request_cycle;event_cycle;deadline;from;to;actual;diagnostic_epoch;diagnostic_replies;next_pc\\n";
  auto fw=[&](int a){return unsigned(c.mem[a])+256u*c.mem[a+1];};
  auto f8row=[&](u64 at,u16 p){
   f8<<dec<<at<<';'<<hex<<p<<dec<<';'<<client.generation<<';'<<client.snap_blocks<<';'<<hex<<c.PC<<dec<<';'
    <<unsigned(c.mem[0xc9])<<';'<<fw(0x6e)<<';'<<fw(0x1a)<<';'<<fw(0x48)<<';'<<fw(0x50)<<';'<<fw(0x52)<<';'<<fw(0x54)<<';'
    <<unsigned(c.mem[0x56])<<';'<<unsigned(c.mem[0x57])<<';'<<fw(0x4526)<<';'<<fw(0x4528)<<';'
    <<unsigned(c.mem[0x46ce])<<';'<<unsigned(c.mem[CELL])<<'\\n';
  };
  auto log_mail=[&](const char* tag){
   mail_log<<tag<<';'<<dec<<mail.id<<';'<<mail.requested<<';'<<c.cycles<<';'<<mail.deadline<<';'<<mail.from<<';'<<mail.to<<';'
           <<unsigned(c.mem[CELL])<<';'<<client.generation<<';'<<client.snap_blocks<<';'<<hex<<c.PC<<'\\n';
  };
  // Simulated host observes completed factory replies only; it submits two requests to a separate queue.
  auto host_event=[&](unsigned epoch,unsigned old_count,unsigned new_count,u64 at){
   if(epoch!=1||old_count==new_count||!(new_count==12||new_count==16))return;
   if(mail.id||new_count!=12+4*issued)throw runtime_error("mailbox order/overlap");
   ++issued;mail={issued,issued==1?OLD:NEW,issued==1?NEW:OLD,at,at+2000000};
   log_mail("host_submit");
  };
  unsigned samples=0,generation=1;''')
patch('   bool had_ti=c.ti_raised;\n   step(c);','''   if(mail.id&&c.cycles>=mail.deadline)throw runtime_error("calibration mailbox expired before safe boundary");
   bool had_ti=c.ti_raised;
   step(c);''')
patch('   if(c.PPC==pc){\n    if(read_pc)', '''   if(c.PPC==pc){
    if(pc==0x9357||pc==0x935e||pc==0x9375||pc==0x937d||pc==0x93d0)f8row(before,pc);
    if(pc==0x937d&&mail.id){
     if(c.PC!=0x9382||fw(0x6e)!=0xf8ce||c.inst_state<mcs96_device::STATE_FETCH||
        c.cycles>=mail.deadline||client.generation!=1||client.snap_blocks>=127||mail.id!=handled+1)
      throw runtime_error("calibration boundary/profile");
     // The previous lookup and filter have completed. The factory peripheral
     // advances normally; no guest cycles are skipped or spent waiting.
     if(edit){
      if(c.mem[CELL]!=mail.from)throw runtime_error("calibration expected value mismatch");
      c.mem[CELL]=u8(mail.to);
      if(c.mem[CELL]!=mail.to)throw runtime_error("calibration readback mismatch");
      log_mail("vm_commit");
     }else{
      if(c.mem[CELL]!=OLD)throw runtime_error("control ROM mismatch");
      log_mail("control_no_mutation");
     }
     ++handled;mail={};
    }
    if(read_pc)''')
patch('    client.input(frame.start+25000,decoded);','''    auto old_count=client.snap_blocks;
    client.input(frame.start+25000,decoded);
    host_event(client.generation,old_count,client.snap_blocks,c.cycles);''')
patch(' row(n);\n cerr<<dec<<"GENERATION,', ''' if(issued!=2||handled!=2||mail.id||!equal(rom.begin(),rom.end(),c.mem.begin()+32768)){
   state="error: incomplete mailbox or ROM backing not restored";rc=2;
 }
 row(n);
 cerr<<dec<<"GENERATION,''')
(d/'main.cpp').write_text(s)

