from pathlib import Path
import sys
out=Path(sys.argv[1])
src=Path(__file__).parent.parent/'agent_online36/scenario_final.csv'
rows=[r.split(';') for r in src.read_text().splitlines()]
srcrows=[(int(t),k,i,v) for t,k,i,v in rows]
# Extend one native HSI+P23 template period; preserve missing-tooth gap and phase.
ref=50_400_000
period=720_000
rows=[r for r in srcrows if r[0]<ref]
template=[(t-ref,k,i,v) for t,k,i,v in srcrows if ref<=t<ref+period and k in {'HSI','P23'}]
assert len(template)>200
assert template==[(t-ref-period,k,i,v) for t,k,i,v in srcrows if ref+period<=t<ref+2*period and k in {'HSI','P23'}]
for start in range(ref,1_650_000_000,period):
 rows.extend((start+offset,k,i,v) for offset,k,i,v in template)
rows.sort(key=lambda r:r[0])
with out.open('w') as f:
 for row in rows:f.write(';'.join(map(str,row))+'\n')
