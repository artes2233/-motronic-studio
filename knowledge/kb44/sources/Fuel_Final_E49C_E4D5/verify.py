import collections,csv,json,hashlib
from pathlib import Path
p=Path(__file__).resolve().parent
root=p.parent
report={}
def model(x,f,a,b,k):
    if b&4:return max(x,k)
    y=max(0,min(65535,x+(-(f&32767) if f&32768 else f)))
    return max(k,min(65535,y+a))
for n in ('b20','b25','cfaf'):
    out=p/f'native_{n}'; base=root/f'coord51/final/{n}'
    digest={}
    for v in sorted(base.iterdir()):
        x=(out/v.name).read_bytes()
        assert x==v.read_bytes(),v.name
        digest[v.name]=hashlib.sha256(x).hexdigest()
    assert len(digest)==21
    irq=native=minimum=0
    start=None
    with (p/f'{n}.verified.csv').open('w') as f:
        w=csv.writer(f)
        w.writerow(['start_cycle','write_cycle','r42','word411a','word455a','b6','minimum','expected','actual'])
        for r in csv.DictReader((out/'fuel_final.csv').open(),delimiter=';'):
            pc,nextpc=r['pc'],r['next']
            if nextpc=='8015':
                irq+=1;continue
            if pc=='e49c':
                assert start is None
                start=r
            if pc=='e4d0':minimum+=1
            if pc=='e4d5':
                assert start and nextpc=='e4da'
                vals=tuple(int(start[key]) for key in ('r42','ram411a','ram455a','b6','min'))
                assert vals[1]==vals[2]==0 and vals[3]&4==0 and vals[4]==500
                expected=model(*vals)
                actual=int(r['ram44d8_after'])
                assert expected==actual==int(r['r42'])==int(r['r42_after'])
                w.writerow([start['cycle'],r['cycle'],*vals,expected,actual])
                start=None
                native+=1
    assert start is None and native==442 and minimum==3
    steps=boundaries=real_floor=0
    paths=collections.Counter()
    for r in csv.DictReader((p/f'{n}.boundary.csv').open(),delimiter=';'):
        x,f,a,b,k,expected,got,written,s=[int(r[key]) for key in ('r42','word411a','word455a','b6_2','floor','expect','actual','written','steps')]
        assert model(x,f,a,b*4,k)==expected==got==written
        boundaries+=1;steps+=s;real_floor+=k==500
        paths[r['pc_trace']]+=1
    assert boundaries==68254 and steps==509693
    report[n]=dict(boundary_cases=boundaries,boundary_steps=steps,boundary_unchanged_floor=real_floor, distinct_boundary_paths=len(paths), native_chains=native,native_floor=minimum, interrupt_deferrals=irq, unchanged_baseline_files=digest)
(p/'report.json').write_text(json.dumps(report,indent=2)+'\n')
for n,v in report.items(): print(n,v['boundary_cases'],v['boundary_steps'],v['distinct_boundary_paths'],v['native_chains'],v['native_floor'],v['interrupt_deferrals'],len(v['unchanged_baseline_files']))
