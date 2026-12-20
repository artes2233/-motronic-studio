#!/usr/bin/env python3
"""Read-only numerical comparison; no calibration writing or physical ECU actions."""
import csv,hashlib,math,struct,sys,json
from pathlib import Path
assert len(sys.argv)==3, 'usage: compare_fixed.py B20_AT_BIN plot_points.csv'
rom=Path(sys.argv[1]).read_bytes(); assert hashlib.sha256(rom).hexdigest()=='e211d46693c03002f74ff6abf4e817d5052e3d758e60141bd312881912644c44'
points=Path(sys.argv[2]); data=list(csv.DictReader(points.read_text().splitlines())); lut=struct.unpack_from('<256H',rom,0xebfc-0x8000)
assert max(lut)==2872
out=[]
for r in data:
 if r['class']!='blue marker': continue
 v=float(r['V']); q=max(0,float(r['kg_h'])); x=max(0,min(255,(v-1.899)/(4*.003175))); i=int(x)
 raw=lut[i]+(x-i)*(lut[min(255,i+1)]-lut[i]);out.append(dict(v=v,q=q,index=x,raw=raw,div4=raw/4,div8=raw/8))
assert len(out)==8
rmse={k:math.sqrt(sum((r['q']-r[k])**2 for r in out)/len(out)) for k in ('div4','div8')}
print(json.dumps(dict(point_sha=hashlib.sha256(points.read_bytes()).hexdigest(),status='conditional_compare_no_fitted_parameters',rows=out,rmse=rmse),indent=2))
