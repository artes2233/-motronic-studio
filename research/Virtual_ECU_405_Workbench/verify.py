import json,csv
from studio import experiment,ROOT
from bench import run
d=experiment(125,300)
assert d==experiment(125,300)
assert [x[6] for x in d['rows']]==[1320,4,1400,72,1640,72,1520,4,1320,4,1320,4]
assert [x[2] for x in d['rows']]==list(range(3,26,2))
assert [w[1] for w in d['wire'][:3]]==[85,0,129]
assert bytes(w[1] for w in d['wire'][6:16])==b'5040021620'
print('A/B/A, repeat, F6, sequence PASS',d['closed'],len(d['wire']))
for i in range(8):
 rows,_,_=run(1,i,300)
 a=[x[5] for x in rows[1::2]]
 print('MUX',i,a)
 assert (300 in a)==(i==1) and a[0]==a[-1]==852
 assert all(x[5]==33 for x in rows[::2])
for speed,raw in [(80,0),(140,1023),(100,852)]:
 z=experiment(speed,raw)
 print(speed,raw,[x[5] for x in z['rows']])
 assert z['rows'][3][5]==raw and z['rows'][-1][5]==852 and z['rows'][-2][5]==33
for speed,raw in [(79,300),(141,300),(100,-1),(100,1024)]:
 try:experiment(speed,raw)
 except ValueError:continue
 raise AssertionError()
print('Invalid parameters 4/4 PASS')
out=ROOT/'evidence';out.mkdir(exist_ok=True)
(out/'VM405.json').write_text(json.dumps(d,indent=2))
with (out/'VM405.csv').open('w',newline='') as f:
 w=csv.writer(f,delimiter=';');w.writerow('source tick seq job payload_hex raw display unit frequency_percent mux1_input'.split())
 for x in d['rows']:w.writerow(x+[125,300])
(ROOT/'Motronic_405_VM_Demo.html').write_text((ROOT/'panel.html').read_text(encoding='utf8').replace('demo=null','demo='+json.dumps(d)),encoding='utf8')
