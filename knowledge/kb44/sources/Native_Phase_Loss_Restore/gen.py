from pathlib import Path
s=Path('../coord51/main.cpp').read_text()
s=s.replace('static unsigned written=0;','static ofstream phase_bus;\nstatic unsigned written=0;')
s=s.replace(' if(written>=50000)return;',""" if(wr && (a==0x6040||a==0x6041||a==0x6009))phase_bus<<dec<<t<<';'<<hex<<pc<<';'<<a<<';'<<int(v)<<'\\n';
 if(written>=50000)return;""")
s=s.replace(' ofstream dtc(dir/"dtc_read.csv");',""" phase_bus.open(dir/"phase_bus.csv");phase_bus<<"cycle;pc;address;value\\n";
 ofstream ph(dir/"phase.csv");ph<<"cycle;pc;next;a8;a9;d6;400e;46c7;4576;c5;b8;b6;slot;p23;dtc54;r97;ra6;r38;r39;a8_after;400e_after;46c7_after\\n";
 ofstream dtc(dir/"dtc_read.csv");""")
s=s.replace('   step(c);',"""   static const set<unsigned> ppcs={0x9225,0x9230,0x9235,0x9245,0x924f,0x9251,0x9263,0x9266,0x926e,0x927a,0x9280,0x9285,0x9297,0xe195,0xe1c2,0xe1cb,0xe1d0,0xe1fa,0xe7a0,0xe7ad,0xe3fc,0xe401,0xddeb,0xdda0};
   static const auto initial = getenv("PROBE_SAMPLES");bool show = ppcs.count(pc) && (initial || pc!=0xe195);
   if(show){ph<<dec<<c.cycles<<';'<<hex<<pc<<';';}
   unsigned fields[]={c.mem[0xa8],c.mem[0xa9],c.mem[0xd6],c.mem[0x400e],c.mem[0x46c7],c.mem[0x4576],c.mem[0xc5],c.mem[0xb8],c.mem[0xb6],c.mem[0x8e],unsigned(c.external_p23),unsigned(c.mem[0x54])+256*c.mem[0x55],c.mem[0x97],c.mem[0xa6],c.mem[0x38],c.mem[0x39]};
   step(c);
   if(show){ph<<hex<<c.PC<<dec;for(auto f:fields)ph<<';'<<f;ph<<';'<<unsigned(c.mem[0xa8])<<';'<<unsigned(c.mem[0x400e])<<';'<<unsigned(c.mem[0x46c7])<<'\\n';}
""",1)
Path('native.cpp').write_text(s)
if __name__=='__main__':
 for kind in ['loss','good','early']:
  lines=[l.split(';') for l in Path('../agent_fuel_reachability/scenario.csv').read_text().splitlines() if int(l.split(';')[0])<=18000000]
  lines=[x for x in lines if x[1] not in ('HSI','P23') or int(x[0])==0]
  for i,t in enumerate(range(121500,150000000,1500)):
   if i%120<116:lines.append([t,'HSI',1,1-i%2])
  start=6000000 if kind=='early' else 45000000
  for t in range(364500,150000000,360000):
   if kind!='good' and start<=t<75000000:continue
   lines.extend(([t,'P23',0,0],[t+5000,'P23',0,1]))
  Path(kind+'.csv').write_text(''.join(';'.join(map(str,x))+'\n' for x in sorted(lines,key=lambda x:int(x[0]))))
