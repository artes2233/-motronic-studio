from pathlib import Path
p=Path(__file__).resolve().parent
s=(p.parent/'agent_411a_consume/consume.cpp').read_text()
needle=' if(written>=50000)return;'
assert s.count(needle)==1
s=s.replace('static unsigned written=0;','static unsigned written=0;\nstatic ofstream corr6040;')
s=s.replace(needle,''' if(wr&&((a==0x6040&&(pc==0xe3fc||pc==0xe401||pc==0xe504||pc==0xe509||pc==0xe622||pc==0xe627))||(a==0x6009&&pc==0xdf4a)))corr6040<<dec<<t<<';'<<hex<<pc<<';'<<a<<';'<<int(v)<<'\\n';
 if(written>=50000)return;''')
key=' bus.open(dir/"bus.csv");'
s=s.replace(key,''' corr6040.open(dir/"corr6040.csv");
 corr6040<<"cycle;pc;port;byte\\n";
'''+key)
s=s.replace('bool trace=(pc>=0xe49c&&pc<=0xe4d5)||pc==0xcce4||pc==0xccee;','bool trace=(pc>=0xe49c&&pc<=0xe4d5)||pc==0xcce4||pc==0xccee||pc==0xe4ff||pc==0xe61d||pc==0xe518;')
(p/'wire.cpp').write_text(s)
