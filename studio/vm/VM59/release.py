from pathlib import Path as P
import subprocess,sqlite3,zipfile
r=P('retest');r.mkdir()
db=r/'Motronic_405_Knowledge_Base_v59.sqlite'
c=sqlite3.connect(db)
sqlite3.connect('file:../VM58/Motronic_405_Knowledge_Base_v58.sqlite?immutable=1',uri=True).backup(c)
c.execute('create table vm59_runs(name primary key,summary,diagnostics)')
c.execute('create table vm59_notes(content)')
c.execute('insert into vm59_notes values(?)',(P('MASTER59.md').read_text(encoding='utf-8-sig'),))
for n in ['1500-32-0','3000-32-2','delay18000','delay48000','delay180000']+['gap'+str(i) for i in (40,43,44,45,46,48,50,60)]:
 f=P(n+'.csv') if '-' not in n else P('../VM58/checked')/(n+'.csv')
 d=r/n
 subprocess.run(['VM405_59.exe','../Studio7951/Banks/7951 CFAF.dat','../VM56/input6.bin',f,d,'1200000' if n.startswith('gap') else '4000000','0','0','16'],check=True,capture_output=True)
 for k in ('diagnostics.csv','memory.bin','exchange.csv','coverage.csv','bus.csv'):
  assert (d/k).read_bytes()==(P(n)/k).read_bytes()
 c.execute('insert into vm59_runs values(?,?,?)',(n,(d/'summary.txt').read_text(),(d/'diagnostics.csv').read_text()))
c.commit();assert c.execute('pragma integrity_check').fetchone()==('ok',);c.close()
print('13 PASS')
