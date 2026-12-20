from pathlib import Path
base=[s.split(';') for s in Path('../coord51/scenario_final.csv').read_text().splitlines()]
profiles={
    'stock':{},
    't128':{7:128},
    't320':{7:320},
    't512':{7:512},
    't704':{7:704},
    't980':{7:980},
    'low128':{7:128,2:44},
    'low320':{7:320,2:44},
    'mid128':{7:128,2:500},
    'mid320':{7:320,2:500},
    'mid704':{7:704,2:500},
    'high320':{7:320,2:900},
}
p=Path('scenario');p.mkdir(exist_ok=True)
for n,chg in profiles.items():
 rows=[]
 for a,k,i,v in base:
  if k=='ADC':
   if a!='0' and n!='stock': continue
   if a=='0' and int(i) in chg: v=str(chg[int(i)])
  rows.append(';'.join([a,k,i,v]))
 (p/f'{n}.csv').write_text('\n'.join(rows)+'\n')
rows=[s.split(';') for s in (p/'t128.csv').read_text().splitlines()]
for n,m,d in [('t128_fast',5,6),('t128_slow',4,3)]:
 qs=[(int(t)*m//d if k in ('HSI','P23') else int(t),idx,k,i,v) for idx,(t,k,i,v) in enumerate(rows)]
 qs.sort()
 (p/f'{n}.csv').write_text(''.join(f'{t};{k};{i};{v}\n' for t,_,k,i,v in qs))
