from pathlib import Path as P
import subprocess,csv,re
def run(n,lines,steps):
 f=P(n+'.csv');f.write_text('\n'.join(lines)+'\n')
 subprocess.run(['VM405_59.exe','../Studio7951/Banks/7951 CFAF.dat','../VM56/input6.bin',f,n,str(steps),'0','0','16'],capture_output=True,check=True)
 r=(P(n)/'summary.txt').read_text()
 print(n,*[re.search(r'\b'+k+r'=(\d+)',r)[1] for k in ['HSI_lost','software_resets','streams']],[(x['pc_hex'],x['cycle'],x['r1c']) for x in csv.DictReader((P(n)/'diagnostics.csv').open(),delimiter=';') if x['event']=='ff'][:2])
def src(t):return P(f'../VM58/checked/{t}-32-0.csv').read_text().splitlines()
for delay in [18000,48000,180000]:
 run('delay'+str(delay),[str(int(t)+delay)+';'+x if x.startswith('HSI') else t+';'+x for t,x in (s.split(';',1) for s in src(1500))],4000000)
for gap in [40,43,44,45,46,48,50,60]:
 run('gap'+str(gap),[s for s in src(3000) if not 2010*6000<int(s.split(';')[0])<=(2010+gap)*6000],1200000)
for n in ('1500-32-0','3000-32-2'):
 for f in ('memory.bin','bus.csv','coverage.csv','exchange.csv'):
  assert (P(n)/f).read_bytes()==(P('../VM58/checked')/n/f).read_bytes()
print('dual trace PASS')
