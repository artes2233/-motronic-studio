from pathlib import Path as P
s=P('../agent_crank_scale/native.cpp').read_text()
s=s.replace(' if(cmd==112||cmd==32)hso',' hso')
s=s.replace('static unsigned written=0;',"""static ofstream ports;
static unsigned written=0;""")
s=s.replace(' if(written>=50000)return;',""" if(wr && (a==0x6040||a==0x6041||a==0x6009))ports<<dec<<t<<';'<<hex<<pc<<';'<<a<<dec<<';'<<unsigned(v)<<'\\n';
 if(written>=50000)return;""")
s=s.replace(' ofstream dtc(dir/"dtc_read.csv");',""" ports.open(dir/"ports.csv");ports<<"cycle;pc;address;byte\\n";
 ofstream state_log(dir/"state.csv");state_log<<"cycle;pc;exec;next;b6;b7;a8;a9;ba;be;c5;a0;b1;b2;b3;r8e;r8f;cd;de;400a;4472;hold;cam\\n";
 array<unsigned,18> prev{};
 ofstream dtc(dir/"dtc_read.csv");""")
s=s.replace('0x8b83,0xde84,', '0x8712,0x873c,0x8757,0x8762,0x876a,0x876d,0x87ae,0x87d2,0x8ab2,0x8b83,0x8bca,0x8bcf,0xbd45,0xbd48,0xbd4b,0xbd8e,0xbd94,0xbd97,0xbd99,0xbd9c,0xbd9e,0xbdcd,0xbdd0,0xbdd3,0xbddd,0xbde2,0xbde5,0xbdee,0xbdf3,0xbdf6,0xbdff,0xbe04,0xbe07,0xd860,0xd88a,0xd8e9,0xde84,')
s=s.replace('40_after;42_after', '40_after;42_after;r2c;r2e;r7c;r8f_pre;cam_pre;queued112_pre;hold_pre;r2c_after;r2e_after;r7c_after;r8f_after;46c2;46c3;46c4;46c2_after;46c3_after;46c4_after;cam_after')
s=s.replace('   string raw;', '''   string raw,more,ctr;
   if(tprobe){
    ctr=to_string(c.mem[0x46c2])+';'+to_string(c.mem[0x46c3])+';'+to_string(c.mem[0x46c4]);
    unsigned q112=0;for(auto e:c.cam)if(e.cmd==0x70)++q112;
    for(unsigned x:{w(0x2c),w(0x2e),w(0x7c),unsigned(c.mem[0x8f]),unsigned(c.cam.size()),q112,unsigned(c.holding_valid)})more+=';'+to_string(x);
   }''')
s=s.replace("<<w(0x42)<<'\\n';", "<<w(0x42)<<more<<';'<<w(0x2c)<<';'<<w(0x2e)<<';'<<w(0x7c)<<';'<<unsigned(c.mem[0x8f])<<';'<<ctr<<';'<<unsigned(c.mem[0x46c2])<<';'<<unsigned(c.mem[0x46c3])<<';'<<unsigned(c.mem[0x46c4])<<';'<<c.cam.size()<<'\\n';")
s=s.replace('   if(tprobe)rpm<<',"""   array<unsigned,18> now={c.mem[0xb6],c.mem[0xb7],c.mem[0xa8],c.mem[0xa9],c.mem[0xba],c.mem[0xbe],c.mem[0xc5],c.mem[0xa0],c.mem[0xb1],c.mem[0xb2],c.mem[0xb3],c.mem[0x8e],c.mem[0x8f],c.mem[0xcd],c.mem[0xde],c.mem[0x400a],w(0x4472),c.holding_valid};
   if(now!=prev){state_log<<dec<<ct<<';'<<hex<<pc<<';'<<c.PPC<<';'<<c.PC<<dec;for(auto x:now)state_log<<';'<<x;state_log<<';'<<c.cam.size()<<'\\n';prev=now;}
   if(tprobe)rpm<<""")
P('native.cpp').write_text(s)
src=P('../agent_phase_loss/good.csv').read_text().splitlines()
start=10920000
cases={'good':start,'one_rev':start+180000,'five':start+900000,'six':start+1080000,'long':start+4500000,'held':10**18}
for k,end in cases.items():
 rows=[]
 for x in src:
  t,ty,i,v=x.split(';');t=int(t)
  if t>=60000000:break
  if ty=='HSI' and start<=t<end:continue
  rows.append(x)
 P(k+'.csv').write_text('\n'.join(rows)+'\n')
