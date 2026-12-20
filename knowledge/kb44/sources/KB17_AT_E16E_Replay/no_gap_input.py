from pathlib import Path
p=Path(__file__).resolve().parent
rows=[(int(t),k,i,v) for l in (p/'reset08/scenario.csv').read_text().splitlines() for t,k,i,v in [l.split(';')]]
new=[(t,'HSI','1',str(((t-12060000)//3000)&1)) for t in range(12063000,15663000,3000)]
r=sorted(rows+new,key=lambda x:x[0])
(p/'no_gap.csv').write_text('\n'.join(';'.join(map(str,x)) for x in r)+'\n')
