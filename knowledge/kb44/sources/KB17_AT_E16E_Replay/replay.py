"""Run from clean directory: python replay.py KB16.sqlite RESET08.zip DOT31.zip output_dir"""
import sys, pathlib, zipfile, sqlite3, hashlib, subprocess, json, re
base, reset, dot31, out=map(pathlib.Path,sys.argv[1:]);out.mkdir(exist_ok=False)
sha=lambda b:hashlib.sha256(b).hexdigest()
assert sha(base.read_bytes())=='346ca1426e646b8bf2207ca73d997e6479f9bdb52e847f3b8550ca691ac01f2a'
assert sha(reset.read_bytes())=='502c4f383fef57774b46b20022cc319f2e8756993165faa91a0136bffa21f6c8'
assert sha(dot31.read_bytes())=='30d3ab26d6e294c9edc748e4e975ff3cb4727dc121db4c93b2008696fcfedf91'
with zipfile.ZipFile(reset) as z:
 for line in z.read('SHA256SUMS').decode().splitlines():
  h,n=line.split();assert sha(z.read(n))==h
 z.extractall(out)
with zipfile.ZipFile(dot31) as z: (out/'no_gap_input.py').write_bytes(z.read('no_gap_input.py'))
assert sha((out/'scenario.csv').read_bytes())=='9abeb864eb7d9002234bee535814713f308e41a855f9cbf2384ad00e09ded064'
with sqlite3.connect(f'file:{base.resolve()}?mode=ro',uri=True) as c:
 for id,n in [(6,'mask'),(14,'b20'),(15,'b25')]:
  h,b=c.execute('select sha256,content from sources where id=?',(id,)).fetchone();assert sha(b)==h;(out/f'{n}.bin').write_bytes(b)
(out/'reset08').mkdir();(out/'reset08/scenario.csv').write_bytes((out/'scenario.csv').read_bytes())
subprocess.run([sys.executable,'no_gap_input.py'],cwd=out,check=True)
assert sha((out/'no_gap.csv').read_bytes())=='db2e83bd5e1a31fa4ef506683be74f6bac85f5edf69210a7f13d5aa405448618'
subprocess.run(['g++','-O2','-fwrapv','-std=c++17','main.cpp','-o','vm'],cwd=out,check=True)
for n,cycle,step in [('b20',12243248,911131),('b25',12243238,915401)]:
 with (out/f'{n}.stdout').open('w') as a,(out/f'{n}.branch.log').open('w') as b:
  subprocess.run(['./vm',n+'.bin','mask.bin','no_gap.csv','out_'+n,'930000','0','0','16'],cwd=out,stdout=a,stderr=b,check=True)
 s=(out/f'out_{n}/summary.txt').read_text(); assert re.findall(r'RST (\w+) step (\d+) cycle (\d+)',s)==[('e16e',str(step),str(cycle))];assert 'ROM_check=PASS' in s and 'wd=0' in s and 'HSI_lost=0' in s and 'software_resets=1' in s
 print(n,'PASS reproduction of reset, NOT stable run',step,cycle)
