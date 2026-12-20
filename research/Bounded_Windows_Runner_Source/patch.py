import hashlib,pathlib,sys,zipfile
p=pathlib.Path(sys.argv[1]); assert hashlib.sha256(p.read_bytes()).hexdigest()=='662a2bf73b80e5afe821ee211a8d9b92fd03738a3056d0a48afb1ffda3e93b57'
out=pathlib.Path(sys.argv[2])
with zipfile.ZipFile(p) as z:
 for n in ('board.inc','core58.inc'):
  with (out/n).open('xb') as f: f.write(z.read(n))
 s=z.read('bench.cpp').decode()
 assert s.count('ofstream ')==2 and s.count('=ofstream(')==1
 s=s.replace('static ofstream adc_out,write_out;','#include "bounded.inc"\nstatic bounded::File adc_out,write_out;')
 s=s.replace('ofstream trace(', 'bounded::File trace(')
 s=s.replace('auto summary=ofstream(dir/"summary.txt");','bounded::File summary(dir/"summary.txt");')
 s=s.replace('summary<<report.str();cout<<report.str();','summary<<report.str();\n for(auto* f:{&trace,&frames,&speed,&maps,&diag,&stats,&summary,&adc_out,&write_out})f->finish();\n cout<<report.str();')
 assert s.count('->finish()')==1 and 'ofstream' not in s
 with (out/'bench_bounded.cpp').open('x',encoding='utf-8',newline='\n') as f:f.write(s)
