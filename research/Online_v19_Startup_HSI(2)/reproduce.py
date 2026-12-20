from pathlib import Path as P
import sqlite3,hashlib,subprocess,sys,os,shutil
sha=lambda b:hashlib.sha256(b).hexdigest()
p=P(sys.argv[1]).resolve();assert sha(p.read_bytes())=='38e69dfa9fff5d64644944e042c336c5be742fd944b8e219cae3f99f10000e43'
c=sqlite3.connect(p.as_uri()+'?mode=ro',uri=True);assert c.execute('pragma integrity_check').fetchall()==[('ok',)] and not c.execute('pragma foreign_key_check').fetchall()
expected={4:'5ca017b7a13fcaa4a693da0e4b378e8b9ae4872778b40ffba22ea45f986b8f7b',6:'5923ed1baf97bf52dcd9b01f62e9414239412af846ad310ae63c539a473e61b8'}
for i,h,b in c.execute('select id,sha256,content from sources where id in (4,6)'):
 assert sha(b)==h.lower()==expected.pop(i);P(f'source{i}.bin').write_bytes(b)
assert not expected
assert sha(P('core58.inc').read_bytes())=='b9aa4d3c9cfd55e37d5bda422890faa5042046c8385f3c193d998844861b1308'
assert sha(P('base.csv').read_bytes())=='7dc172680ac6f14ca0c9e3faa14abd88cc9a8f0d681b816fcf91e1660307e105'
P('mirror4.csv').write_text('0;RAM;0;4\n'+P('base.csv').read_text());r=[]
for l in P('base.csv').read_text().splitlines():
 a=l.split(';');t=int(a[0]);a[0]=str(t+180000 if t else 0);r.append(';'.join(a))
P('stationary180k.csv').write_text('\n'.join(r)+'\n')
P('strict').mkdir(exist_ok=True)
for n in ['core58.inc','board.inc','timing.inc','tests.inc','online.inc']:shutil.copyfile(n,'strict/'+n)
p=P('strict/core58.inc');b=p.read_bytes();old=b'if(hsi_valid&&!extra_hsi){extra_hsi=true;extra_tags=u8(1u<<(2*pin));}else capture_drops++;';assert b.count(old)==1;p.write_bytes(b.replace(old,b'capture_drops++;'));assert sha(p.read_bytes())=='86e94baec04b2bd10211c063e5f35c3cc97ce3fb615b0412ade28ace0f62547e'
# -I strict cannot override quoted includes in same source dir. Stage source alongside strict core.
shutil.copyfile('probe.cpp','strict/probe.cpp')
for src,exe in [('probe.cpp','probe'),('strict/probe.cpp','probe_strict')]:subprocess.run(['g++','-O2','-fwrapv','-std=c++17',src,'-o',exe],check=True)
for name in ['base','mirror4','stationary180k','strict_base']:
 # archive contains logs; use a clean workdir or move evidence dirs before reproducing
 with open(name+'.log','w') as f:subprocess.run(['./probe_strict' if name=='strict_base' else './probe','source4.bin','source6.bin',('base' if name=='strict_base' else name)+'.csv',name,'4000000','0','0','16'],env=dict(os.environ,ALIGN_VM='1'),stdout=f,check=True)
subprocess.run([sys.executable,'verify.py'],check=True)
