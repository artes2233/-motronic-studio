from pathlib import Path as P
src=P('../agent_online47/native')
s=(src/'group_client.inc').read_text()
a=s.index(' void setup(');b=s.index(' bool issue(',a)
s=s[:a]+''' void setup(unsigned gen){
  generation=gen;
  for(unsigned g=0;g<8;++g){
    plan.push_back({1,2,0xfe,0,0x00ae});
    plan.push_back({1,2,0xfe,0,0x00cd});
    plan.push_back({1,2,0xfe,0,0x00ae});
  }
  if(!next_snapshot())throw std::runtime_error("empty plan");
 }
'''+s[b:]
P('group_client.inc').write_text(s)
m=(src/'main.cpp').read_text()
m=m.replace(' ofstream dtc(dir/"dtc_read.csv");',""" ofstream angle(dir/"angle.csv");
 angle<<"cycle;pc;exec;next;88;ad;ae;af;cd;00b0;b6;b7;3a;3e;38;445a;4472;r1e;dst_word;ae_after;af_after;3a_after;3e_after;r1e_after;20_after\\n";
 ofstream dtc(dir/"dtc_read.csv");""")
m=m.replace('   step(c);\n   if(dprobe)',"""   auto aw=[&](unsigned q){return unsigned(c.mem[q])+256u*c.mem[(q+1)&65535];};
   static const set<unsigned> apcs={0xa386,0xa3cc,0xa3cf,0xe745,0xe748,0xe74c,0xe74f,0xe7a0,0xe803,0xe811,0x2c5a,0xbeeb,0xe085,0xe08b};
   bool aprobe=apcs.count(pc);auto atc=c.cycles;string as;
   if(aprobe)for(auto q:{unsigned(c.mem[0x88]),unsigned(c.mem[0xad]),unsigned(c.mem[0xae]),unsigned(c.mem[0xaf]),unsigned(c.mem[0xcd]),unsigned(c.mem[0xb0]),unsigned(c.mem[0xb6]),unsigned(c.mem[0xb7]),aw(0x3a),aw(0x3e),aw(0x38),aw(0x445a),aw(0x4472),aw(0x1e),aw(aw(0x1e))})as+=';'+to_string(q);
   step(c);
   if(aprobe)angle<<dec<<atc<<';'<<hex<<pc<<';'<<c.PPC<<';'<<c.PC<<dec<<as<<';'<<unsigned(c.mem[0xae])<<';'<<unsigned(c.mem[0xaf])<<';'<<aw(0x3a)<<';'<<aw(0x3e)<<';'<<aw(0x1e)<<';'<<aw(0x20)<<'\\n';
   if(dprobe)""")
P('main.cpp').write_text(m)
rows=[(int(t),k,i,v) for t,k,i,v in (x.split(';') for x in P('../agent_online44/native/scenario.csv').read_text().splitlines()) if int(t)<97000000]
rows=[x for x in rows if (x[1],x[2])!=('ADC','0')]
rows +=[(0,'ADC','0','111'),(24000000,'ADC','0','400'),(36000000,'ADC','0','800'),(49000000,'ADC','0','111'),(62000000,'ADC','0','450')]
P('scenario.csv').write_text(''.join(';'.join(map(str,x))+'\n' for x in sorted(rows)))
