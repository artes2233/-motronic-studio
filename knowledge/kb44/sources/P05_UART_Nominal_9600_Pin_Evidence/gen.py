from pathlib import Path as P
src=P('../agent_rpm_scale')
s=(src/'main.cpp').read_text()
s=s.replace('static ofstream bus,serial;','static ofstream bus,serial,pinlog;\nstatic mcs96_device* audit=nullptr;')
t=' serial<<dec<<t<<\';\'<<hex<<pc'
assert t in s
s=s.replace(t,''' if(audit){
  auto &c=*audit;
  pinlog<<dec<<t<<';'<<hex<<pc<<';'<<unsigned(a)<<';'<<unsigned(val)<<';'<<unsigned(con)<<';'<<baud<<';'<<unsigned(c.ioc1)<<';'<<unsigned(c.wsr)<<';'<<unsigned(c.mem[0xc7])<<';'<<unsigned(c.mem[0x10])<<';'<<unsigned(c.mem[0x46b0])<<';'<<unsigned(c.tx9)<<';'<<dec<<busy<<';'<<deadline<<'\\n';
 }
'''+t)
s=s.replace(' c.serial_observer=serial_record;', ' c.serial_observer=serial_record;') # stock line has no preceding space here
s=s.replace('c.serial_observer=serial_record;', '''c.serial_observer=serial_record;audit=&c;
 pinlog.open(dir/"uart_pins.csv");pinlog<<"cycle;pc;reg;value;spcon_before;baud_before;ioc1;wsr;c7;p2_latch;46b0;tx9_before;busy_before;deadline\\n";
 ofstream muxpath(dir/"paths.csv");muxpath<<"cycle;pc;exec;next;ioc1;ioc1_after;spcon;spcon_after;baud;baud_after;rxd_pending;rx;rx9;c7;p2\\n";''')
s=s.replace('   step(c);\n   if(aprobe)', '''   auto iocp=c.ioc1;auto conp=c.con;auto baup=c.baud;
   auto c7p=c.mem[0xc7];auto port=c.mem[0x10];auto rxp=c.rx;auto rx9p=(c.status>>7);auto rpend=c.rx_unread;auto ppcy=c.cycles;
   step(c);
   bool hsp=pc==0x2fae||pc==0x3048||pc==0x22b5||pc==0x22d9||pc==0x23d3||pc==0x23da||pc==0x23e8||pc==0x2eec;
   if(hsp||iocp!=c.ioc1||conp!=c.con||baup!=c.baud||(rpend&&!c.rx_unread)){
    muxpath<<dec<<ppcy<<';'<<hex<<pc<<';'<<c.PPC<<';'<<c.PC<<';'<<unsigned(iocp)<<';'<<unsigned(c.ioc1)<<';'<<unsigned(conp)<<';'<<unsigned(c.con)<<';'<<baup<<';'<<c.baud<<';'<<unsigned(rpend)<<';'<<unsigned(rxp)<<';'<<unsigned(rx9p)<<';'<<unsigned(c7p)<<';'<<unsigned(port)<<'\\n';
   }
   if(aprobe)''')
P('main.cpp').write_text(s)
