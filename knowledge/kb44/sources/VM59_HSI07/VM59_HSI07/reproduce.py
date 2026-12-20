import sys, pathlib, subprocess, tempfile, re, hashlib
p=pathlib.Path(__file__).resolve().parent
rom,mask=map(lambda s:pathlib.Path(s).resolve(),sys.argv[1:3])
assert rom.stat().st_size==32768 and mask.stat().st_size==8192
print('rom',hashlib.sha256(rom.read_bytes()).hexdigest(),'mask',hashlib.sha256(mask.read_bytes()).hexdigest())
with tempfile.TemporaryDirectory() as td:
 t=pathlib.Path(td); vm=t/'vm'; subprocess.run(['g++','-O2','-fwrapv','-std=c++17',str(p/'main.cpp'),'-o',str(vm)],check=True)
 for d,expected in [(0,6),(12000,2),(24000,0),(36000,0),(48000,0)]:
  rows=[]
  for line in (p/'scenario_start.csv').read_text().splitlines():
   time,k,i,v=line.split(';'); rows.append((int(time)+(d if k=='HSI' else 0),k,i,v))
  scenario=t/f's{d}.csv'; scenario.write_text('\n'.join(';'.join(map(str,x)) for x in sorted(rows,key=lambda x:x[0]))+'\n')
  out=t/f'out{d}'; subprocess.run([str(vm),str(rom),str(mask),str(scenario),str(out),'20000','0','0','16'],check=True,stdout=subprocess.DEVNULL)
  summary=(out/'summary.txt').read_text().splitlines()[0]; print(d,summary); assert int(re.search(r'HSI_lost=(\d+)',summary)[1])==expected
print('PASS 5/5')
