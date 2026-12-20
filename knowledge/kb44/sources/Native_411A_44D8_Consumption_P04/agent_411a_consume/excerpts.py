from pathlib import Path
from hashlib import sha256
import gzip
p=Path(__file__).resolve().parent
interval=1540800000
for n in ('b25','cfaf','control'):
 f=p/n/'consumption.csv'
 with f.open() as r:
  with (p/'evidence'/f'{n}.native_tail.csv.gz').open('wb') as out:
   with gzip.GzipFile(filename='',mode='wb',fileobj=out,mtime=0) as z:
    z.write(r.readline().encode())
    for s in r:
     if int(s.split(';',1)[0])>=interval:z.write(s.encode())
