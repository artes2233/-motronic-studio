from pathlib import Path
import csv
p=Path(__file__).resolve().parent
u=set()
for k,expected,writes in [('b20',811,809),('b25',812,810),('cfaf',812,810)]:
 rows=list(csv.DictReader((p/k/'ram_usage.csv').open(),delimiter=';'))
 assert len(rows)==8192
 a={int(r['addr'],16) for r in rows if int(r['read']) or int(r['write'])}
 assert len(a)==expected and max(a)==0x47b0 and min(a)==0x4000
 assert sum(int(r['read'])>0 for r in rows)==449
 assert sum(int(r['write'])>0 for r in rows)==writes
 assert not any(int(r['init_write']) for r in rows)
 m={int(r['addr'],16) for r in rows if int(r['mask_2600_2fff_read']) or int(r['mask_2600_2fff_write'])}
 assert len(m)==29 and max(m)<0x4800
 assert 'status=client_done' in (p/k/'summary.txt').read_text()
 print(k,len(a),hex(max(a)),len(m),'PASS')
 u|=a
assert len(u)==812
print('All three union 812; upper 6 KiB unobserved in this scenario.')
