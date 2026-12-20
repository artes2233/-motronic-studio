from pathlib import Path
import csv, hashlib, json, zipfile
d=Path(__file__).resolve().parent
src=d.parent/'recover_1554/Motronic_405_Fuel58_CFAF_C968.zip'
assert hashlib.sha256(src.read_bytes()).hexdigest()=='31b8a5622d34d5990254f9fc5efda802c27b693ea32f2fbb8df4411c8a5db95a'
def parse(p):return list(csv.DictReader(p,delimiter=';'))
with zipfile.ZipFile(src) as z:
 print(z.namelist())
 matches=[x for x in z.namelist() if x.endswith('c968.csv')]
 assert len(matches)==1,matches
 text=z.read(matches[0]).decode().splitlines()
 base=list(csv.DictReader(text,delimiter=';'))
def read(k):return parse((d/k/'c968.csv').open())
h,l=read('hold650'),read('late-break')
def pc(a,x):return [r for r in a if r['pc']==x]
def s(r):return int(r['cycle'])
assert not(pc(h,'c93e') or pc(h,'c968'))
b=pc(base,'c93e'); a=pc(l,'c93e')
assert len(b)==250 and len(a)==500
assert [(r['cycle'],r['prev4534'],r['4534']) for r in b]==[(r['cycle'],r['prev4534'],r['4534']) for r in a[:250]]
for half in (a[:250],a[250:]):
 assert [(int(r['prev4534']), int(r['4534'])) for r in half]==[(i,i-1) for i in range(250,0,-1)]
resets=[r for r in pc(l,'c9b6') if r['prev4534']=='0' and r['4534']=='250']
assert len(resets)==1 and s(resets[0])==1832188192 and resets[0]['adc6']=='128'
assert len(pc(l,'c968'))==1 and s(pc(l,'c968')[0])==1852591242
r=pc(l,'c968')[0];assert r['prev4114']=='64512' and r['4114']=='0' and r['4112']=='34304'
for k in ('hold650','late-break'):
 t=(d/k/'summary.txt').read_text()
 assert all(x in t for x in ('steps=140000000','ROM_check=PASS','software_resets=0','overruns=0','collisions=0','HSI_lost=0','wd=0'))
print('PASS 280M new instructions; 250+250 consecutive accepted writes; window reset at 1832188192; C968 delayed to 1852591242')
