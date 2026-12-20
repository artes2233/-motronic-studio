from pathlib import Path
import gzip
p=Path(__file__).resolve().parent
for k in ('b25','cfaf','control'):
 for name in ('corr6040','consumption','exchange'):
  with (p/k/(name+'.csv')).open() as a,(p/'evidence'/f'{k}.{name}.csv.gz').open('wb') as out:
   with gzip.GzipFile(filename='',mode='wb',fileobj=out,mtime=0) as b:
    b.write(a.readline().encode())
    for r in a:
     t=int(r.split(';',1)[0])
     if 700000<t<800000 or t>1540850000:b.write(r.encode())
