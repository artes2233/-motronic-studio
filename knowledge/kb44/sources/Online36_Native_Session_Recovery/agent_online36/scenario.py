from pathlib import Path
p=Path(__file__).resolve().parent
rows=[l.split(';') for l in (p/'scenario_final.csv').read_text().splitlines()]
# Retain normal waveform through commanded close, then double external HSI/P23 rates.
ref=21800000
for row in rows:
    t=int(row[0])
    if t>ref and row[1] in {'HSI','P23'}:
        row[0]=str(ref+(t-ref)//2)
rows.sort(key=lambda x:int(x[0]))
(p/'scenario_high.csv').write_text(''.join(';'.join(r)+'\n' for r in rows))
