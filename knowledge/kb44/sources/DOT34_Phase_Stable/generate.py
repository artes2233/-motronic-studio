from pathlib import Path
p=Path(__file__).resolve().parent
rows=[(int(t),k,i,v) for l in (p/'original_scenario.csv').read_text().splitlines() for t,k,i,v in [l.split(';')]]
# Restore ONLY intentional pause, retaining exact observed period and tooth phase.
new=[(t,'HSI','1',str((t//3000)&1)) for t in range(12063000,15663000,3000) if 0<t%360000<=348000]
assert len(new)==1160
r=sorted(rows+new,key=lambda x:x[0]);(p/'phase_preserved.csv').write_text('\n'.join(';'.join(map(str,x)) for x in r)+'\n')
