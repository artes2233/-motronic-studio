from pathlib import Path as P
s=P('../agent_online44/native/main.cpp').read_text()
s=s.replace('if(pc==0x2fae){','if(pc==0x2fae && (!getenv("NO_DIAG")||!*getenv("NO_DIAG"))){')
s=s.replace(' ofstream dtc(dir/"dtc_read.csv");',""" ofstream rstlog(dir/"e16e.csv");
 rstlog<<"cycle;pc;exec;next;psw;t1;t2;2c;2e;30;32;38;54;56;57;58;6a;9c;400e;4472;limit;dtc_end;target;target_value;last_hsi;n_hsi;client_done;after38;after54;after58;after400e;aftertarget;after4472;after9c;afterPSW\\n";
 auto w=[&](unsigned a){return unsigned(c.mem[a])+256u*c.mem[(a+1)&65535];};
 ofstream dtc(dir/"dtc_read.csv");""")
s=s.replace(' static ofstream', ' static ofstream')
s=s.replace(' size_t ev=0;u64 edge=period;', ' u64 last_hsi=0,n_hsi=0;size_t ev=0;u64 edge=period;')
s=s.replace('    apply_event(dev,changes[ev++]);', '''    if(changes[ev].kind=="HSI" && changes[ev].id==1){last_hsi=changes[ev].t;++n_hsi;}
    apply_event(dev,changes[ev++]);''')
s=s.replace('   step(c);\n   if(dprobe)',"""   bool rp=(pc>=0xe126&&pc<=0xe195)||pc==0xa72f||pc==0xe11a||pc==0xe11d||pc==0xe89c||(c.cycles>=160000000 && c.cycles<160500000 && pc>=0xbd2b && pc<=0xbd7e);
   u64 rt=c.cycles;unsigned dst=(w(0x58)-1)&65535;
   string rs;
   if(rp){
    unsigned rlim=w((w(0x6a)+0xac)&65535);
    for(auto x:{unsigned(c.PSW),unsigned(c.t1),unsigned(c.t2count),w(0x2c),w(0x2e),w(0x30),w(0x32),w(0x38),w(0x54),unsigned(c.mem[0x56]),unsigned(c.mem[0x57]),w(0x58),w(0x6a),unsigned(c.mem[0x9c]),unsigned(c.mem[0x400e]),w(0x4472),rlim,w(0x4102),dst,unsigned(c.mem[dst])})rs+=';'+to_string(x);
    rs+=';'+to_string(last_hsi)+';'+to_string(n_hsi)+';'+to_string(client.snap_blocks);
   }
   step(c);
   if(rp)rstlog<<dec<<rt<<';'<<hex<<pc<<';'<<c.PPC<<';'<<c.PC<<dec<<rs<<';'<<w(0x38)<<';'<<w(0x54)<<';'<<w(0x58)<<';'<<unsigned(c.mem[0x400e])<<';'<<unsigned(c.mem[dst])<<';'<<w(0x4472)<<';'<<unsigned(c.mem[0x9c])<<';'<<unsigned(c.PSW)<<'\\n';
   if(dprobe)""")
P('main.cpp').write_text(s)
rr=[(int(t),k,i,v) for t,k,i,v in (l.split(';') for l in P('../agent_online44/native/scenario.csv').read_text().splitlines())]
end=160000000
for md in ['finite','tile','fill50','fill160','crank_end','cam_end']:
 until=50000000 if md=='fill50' else 160000000
 if md=='tile': r=rr
 elif md in ('crank_end','cam_end'): r=[x for x in rr if x[0]<end or x[1]!=('HSI' if md=='crank_end' else 'P23')]
 else:
  r=[x for x in rr if x[1] not in ('HSI','P23') or x[0]<until]
  if md.startswith('fill'):
   old=[x for x in r if x[1]=='HSI'][-1]
   r+= [(t,'HSI','1',str((int(old[3])+j+1)%2)) for j,t in enumerate(range(old[0]+3000,193000000,3000))]
   r += [x for x in rr if x[1]=='P23' and until<=x[0]<193000000]
 r=[x for x in r if x[0]<193000000]
 P(md+'.csv').write_text(''.join(';'.join(map(str,x))+'\n' for x in sorted(r)))
