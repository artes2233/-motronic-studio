"""Offline replay. No COM port, no ECU."""
import sys,hashlib,runpy,tempfile,subprocess,csv
from pathlib import Path
def client(p,h):
 assert hashlib.sha256(Path(p).read_bytes()).hexdigest()==h
 return runpy.run_path(p)
old=client(sys.argv[1],'70168c8015e881d2f1cc352926b594aa155bc099a23d58ce388cfd3e3bdffa01')
zero=client(sys.argv[2],'729af095714e7aee51fe1eac3ac7dd743d744302e7bd73a6050bef91fb7a13e7')
with tempfile.TemporaryDirectory() as td:
 fixed=Path(td)/'m31_951_client.py'
 fixed.write_bytes(Path(sys.argv[1]).read_bytes())
 subprocess.run(['patch','--batch',fixed,'locked_sum8.patch'],check=True)
 new=runpy.run_path(str(fixed))
class Replay:
 def __init__(self,b):self.b=b
 def reset_input_buffer(self):pass
 def flush(self):pass
 def write(self,b):assert b==bytes.fromhex('522c580127')
 def read(self,n):
  out=self.b[:2];self.b=self.b[2:];return out
def parse(mod,buf):
 try:return mod['read_mem'](Replay(buf),0x582c,1,timeout=0.01,inter_byte_delay=0)[0]
 except TimeoutError:return None
def audit(name):
 rows=[l.split() for l in name.read_text().splitlines()]
 profile,mode,gap=name.stem.split('_')
 end=dict(x.split('=') for x in rows[-1][2:])
 assert all(end[k]=='0' for k in ('rst','wd','drops','collisions'))
 tx=[(int(l[0]),int(l[2],16))for l in rows if l[1]=='TX']
 b=bytes(v for t,v in tx)
 replies=[b[i:i+6] for i in range(len(b)-5) if b[i:i+4]==bytes.fromhex('5b2c5801') and sum(b[i+1:i+5])%256==b[i+5]]
 aa=sum(b[i:i+2]==b'\xaaU' and sum(b[i+2:i+25])%256==b[i+25] for i in range(len(b)-25))
 accepted=sum(l[1]=='ACCEPT' for l in rows)
 writes=[l for l in rows if l[1]=='WR' and l[3]=='582c']
 phases=[]
 for t in (4000000,8000000,12000000,16000000):
  w=[l for l in rows if t<=int(l[0])<t+1000000]
  result={int(l[3],16) for l in w if l[1]=='RETURN' and l[2]=='c319' and l[4:]==['2d','35']}
  reads={(l[3],int(l[4],16)) for l in w if l[1]=='RD' and l[2] in ['3703','3722'] and l[3] in ['582c','f22c']}
  phases.append((sorted(reads),sorted(result)))
 if mode=='isolated':
  assert [r[4] for r in replies]==[85,85,86,85]
  assert [int(l[4],16) for l in writes]==[85,86,85]
  assert end['over']=='0'
  for r in replies:
   assert parse(old,r)==None and parse(new,r)==parse(zero,r)==r[4]
   for bad in [r[:-1],r[:-1]+bytes([r[-1]^1])]:
    assert parse(new,bad)==None
  if profile=='P951match':assert phases==[([('f22c',85)],[26632])]*4
  if not profile.startswith('P951'):assert phases==[([('582c',v)],[q]) for v,q in [(85,26632),(85,26632),(86,26720),(85,26632)]]
  print(profile, [r.hex() for r in replies],phases,'original=0/4 patched=4/4 ZERO=4/4 bad=0/8')
 else:
  assert not replies and not accepted
 return [profile,mode,gap,len(tx),aa,accepted,len(replies),end['over'],end['x'],end['r6e'],str(phases)]
with open('results.csv','w') as f:
 w=csv.writer(f);w.writerow('profile mode gap tx aa55 accepted_bytes replies overruns final_582c R6E observations'.split())
 for name in sorted(Path('traces').glob('*.txt')):w.writerow(audit(name))
