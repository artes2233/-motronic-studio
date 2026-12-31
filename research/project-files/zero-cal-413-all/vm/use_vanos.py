import sys,json;from pathlib import Path;H=str(Path(__file__).resolve().parent);sys.path.insert(0,H)
from scan_vanos import *
e=VM(SRC);drive(e,512);e('adc 2 500');e('adc 0 500');e('ramp 3500 200');e('run 900');e('romclr');e('run 1500')
rr=[int(x.split(':')[0],16) for x in e('rom').split()]
u=json.load(open('use.json'));n=[]
for o,p in L:
    sz,ty,h=info(o,p)
    if any(p<=x<p+sz for x in rr):
        if not u.get(str(o)): n.append(hex(o))
        u.setdefault(str(o),[]);u[str(o)].append('VANOS включён')
json.dump(u,open('usev.json','w'));print('new',n,sum(1 for v in u.values() if v))
