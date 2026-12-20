#!/usr/bin/env python3
"""Offline comparison of two already identified stock RAW lookup tables."""
import struct, hashlib, pathlib, statistics, math, json, sys
a,b=[pathlib.Path(x).read_bytes() for x in sys.argv[1:3]]
assert hashlib.sha256(a).hexdigest()=='e211d46693c03002f74ff6abf4e817d5052e3d758e60141bd312881912644c44'
assert hashlib.sha256(b).hexdigest()=='57302f5be00760fae50a1a4e033a19ba7206b0709201f44d5e21f086f4536822'
A,B=[struct.unpack_from('<256H',x,0xebfc-0x8000) for x in [a,b]]
assert all(x<=y for x,y in zip(A,A[1:])) and all(x<=y for x,y in zip(B,B[1:]))
area=(80/70)**2
rows=[dict(index=i,b20=x,b25=y,ratio=y/x,percent_relative_area=100*(y/x/area-1)) for i,(x,y) in enumerate(zip(A,B))]
def stats(first):
 x=A[first:]; y=B[first:]; z=[b/a for a,b in zip(x,y)]
 slope=sum(a*b for a,b in zip(x,y))/sum(a*a for a in x)
 return dict(n=len(x),least_squares_through_origin=slope,mean_ratio=statistics.mean(z),min_ratio=min(z),max_ratio=max(z),rms_relative_to_nominal_area_pct=100*math.sqrt(statistics.mean([(r/area-1)**2 for r in z])))
print(json.dumps(dict(scope='raw table comparison; nominal geometric scaling only; no physical transfer calibration',nominal_area_ratio=area,sections={str(n):stats(n) for n in [0,32,64,96,128,160]},rows=rows),indent=2))
