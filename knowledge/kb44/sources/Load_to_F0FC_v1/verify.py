import collections
import csv
import hashlib
import json
import zipfile
from pathlib import Path
import sys

work=Path(sys.argv[1]); archive=Path(sys.argv[2])
assert hashlib.sha256(archive.read_bytes()).hexdigest()=="562c23131ea6e72b30d449ad5f70b9ac1956be9b29dee52c31da5fa7a4c9138b"
summary={}
def bracket(b,x):
    n=b[1];v=256-sum(b[2:2+n])
    if x<=v:return 0,0,0,1
    for i,d in enumerate(b[2:n+1]):
        if x<v+d:return i,i+1,x-v,d
        v+=d
    return n-1,n-1,0,1
def lerp(a,b,br):
    _,_,f,d=br
    return a+(1 if b>=a else -1)*(abs(b-a)*f//d)
def table(rom,addr,x,y):
    b=rom[addr-0x8000:];r=bracket(b,x);q=b[2+b[1]:]
    if addr==0xf0da:return lerp(256*q[r[0]],256*q[r[1]],r)
    c=bracket(q,y);body=q[2+q[1]:]
    def row(i):return lerp(256*body[i*q[1]+c[0]],256*body[i*q[1]+c[1]],c)
    return lerp(row(r[0]),row(r[1]),r)
with zipfile.ZipFile(archive) as z:
 for tag,rompath in [('b20','stock25/b20/7951.bin'),('b25','stock25/b25/7951.bin'),('cfaf','temp_audit/7951.bin')]:
    rom=z.read(rompath);folder=work/('final_'+tag)
    neutral={}
    for typ in ['full','ref']:
        prefix='coord49/'+tag+'_'+typ+'/'
        files=[n for n in z.namelist() if n.startswith(prefix) and not n.endswith('/')]
        assert len(files)==(20 if typ=='full' else 19)
        for n in files:assert (folder/Path(n).name).read_bytes()==z.read(n),n
        neutral[typ]=len(files)
    counts=collections.Counter();values=set();pairs=set();calls=[]
    ce=d0=d2=d3=None; filter_input=None; call=None; product=None
    with (folder/'chain.csv').open() as f:
     for raw in csv.DictReader(f):
        a={k:int(v,16 if k=='pc' else 10) for k,v in raw.items()}
        pc=a['pc'];n=a['next_pc']
        if pc==0x883d and n==0x8842:ce=a['ce_after']
        if pc in (0x8842,0xe28f,0xe25a) and n==pc+5:d0=a['d0_after']
        if pc==0x8825 and n==0x8828:d2=a['d2_after']
        if pc==0x8828 and n==0x882b:d3=a['d3_after']
        if pc==0xe294 and n==0xe296:
            assert a['ce']==ce and a['d0']==d0==a['r40']
            delta=d0-ce
            direct=delta>=0 and a['cc']>a['tune'] and a['mode']>1
            fixed=256*d0 if direct else 256*ce+a['rem']+delta*a['weight']
            filter_input=divmod(fixed,256)
            counts['direct' if direct else 'fall' if delta<0 else 'rise' if delta>0 else 'equal']+=1
        if pc==0xe2e8 and n==0xe2ed:
            ce=a['ce_after']
            assert (ce,a['rem_after'])==filter_input
            filter_input=None
        if pc==0xbeb9 and n==0xbebc:
            assert a['ce']==ce
            d2=(ce//50)&255
            assert d2==a['d2_after'];counts['D2']+=1
        if pc==0xbec4 and n==0xbec7:
            assert a['d0']==d0
            d3=(d0//50)&255
            assert d3==a['d3_after'];counts['D3']+=1
        if pc==0x9a52 and n==0x363d:
            desc=0x8224 if a['b6']&2 else 0x8226 if a['b6']&1 else 0x8228
            assert a['r1a']==desc and a['d2']==d2 and a['d3']==d3
            off=int.from_bytes(rom[desc-32768:desc-32766],'little')&8190
            ptr=a['base6e']+off-32768
            addr=int.from_bytes(rom[ptr:ptr+2],'little')
            call=(a['cycle'],desc,addr,a['cd'],d2,d3,table(rom,addr,a['cd'],d2))
        if pc==0x9a55 and n==0x9a59:
            cycle,desc,addr,cd,x,y,k=call
            assert k==a['r48'] and k*a['r1e']==a['product_after']
            product=(a['product_after'],a['r20'])
            calls.append((cycle,hex(desc),hex(addr),cd,x,y,k,a['r1e'],a['product_after']))
            counts[hex(addr)]+=1;values.add(k);pairs.add((x,y));call=None
            counts['D2_differs_from_D3']+=x!=y
            counts['wrong_D3_factor']+=table(rom,addr,cd,y)!=k
        if pc==0x9a65 and n==0x9a6a:
            p,e=product;shift=min(31,32-p.bit_length())
            assert a['r1e']==((p<<shift)>>16)&65535 and a['r20']==(e-shift+1)&255
            counts['normalizations']+=1;product=None
    assert call is None and filter_input is None and product is None and calls
    with (work/(tag+'.calls.csv')).open('w') as f:
        w=csv.writer(f);w.writerow('cycle descriptor table CD D2 D3 R48 R1E product'.split());w.writerows(calls)
    summary[tag]=dict(counts=dict(counts),unique_factors=sorted(values),axis_pairs=len(pairs),neutral=neutral)
(work/'summary.json').write_text(json.dumps(summary,indent=2))
print(json.dumps(summary))
