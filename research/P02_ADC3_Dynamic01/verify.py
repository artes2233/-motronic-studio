import csv, hashlib, re, json, collections
from pathlib import Path
p=Path(__file__).resolve().parent
read=lambda n,f:list(csv.DictReader((p/n/f).open(),delimiter=';'))
sha=lambda f:hashlib.sha256(f.read_bytes()).hexdigest()
comparisons=0
steps=0
for n in ['control','pulse']:
 for f in (p/n).iterdir():
  if f.name=='access463e.csv':continue
  assert sha(f)==sha(p/(n+'_plain')/f.name),f;comparisons+=1
 for name in [n,n+'_plain']:
  s=(p/name/'summary.txt').read_text();assert 'status=complete' in s and 'ROM_check=PASS' in s
  assert all(k+'=0' in s for k in ['resets','watchdog','HSI_lost','HSO_overwrite','overruns','collisions']);steps+=int(re.search(r'steps=(\d+)',s)[1])
 print(n,'observer parity PASS')
rows=[];summ={}
for n in ['control','pulse']:
 a=read(n,'access463e.csv'); c=read(n,'adc_conversions.csv'); w=[r for r in a if r['op']=='W']; rr=[r for r in a if r['op']=='R']; adc=[r for r in c if int(r['command'])&7==3]
 assert len(adc)==len(w)==899 and len(rr)==240
 assert {r['pc'] for r in w}=={'dae4'} and {r['pc'] for r in rr}=={'92ae'}
 for v,z in zip(adc,w):
  t=int(v['cycle']);assert int(z['cycle'])-t==328 and int(z['raw8'])==int(v['raw10'])>>2
  expected=600 if n=='pulse' and 18000000<=t<27000000 else 444;assert int(v['raw10'])==expected
  rows.append([n,t,v['pc'],v['raw10'],z['cycle'],z['pc'],z['raw8']])
 # Every read must match most recent actual write (not observer snapshot).
 j=-1
 for r in rr:
  t=int(r['cycle'])
  while j+1<len(w) and int(w[j+1]['cycle'])<=t:j+=1
  assert j>=0 and r['raw8']==w[j]['raw8']
 assert collections.Counter(r['raw8'] for r in rr)==({'111':180,'150':60} if n=='pulse' else {'111':240})
 print(n,'899 ADC3 -> W +328, 240 latest W -> actual R PASS')
 summ[n]={'writes':len(w),'reads':len(rr)}
with (p/'adc3_publication_join.csv').open('w',newline='') as f:
 q=csv.writer(f);q.writerow(['run','sample_tick','sample_pc','raw10','write_tick','write_pc','raw8']);q.writerows(rows)
a=read('control','adc_conversions.csv');b=read('pulse','adc_conversions.csv')
assert [r for r in a if int(r['cycle'])<18000000]==[r for r in b if int(r['cycle'])<18000000]
for ch in range(8):
 x=[r['raw10'] for r in a if int(r['command'])&7==ch];y=[r['raw10'] for r in b if int(r['command'])&7==ch]
 if ch!=3:assert x==y,(ch,len(x),len(y))
print('ADC pre-stimulus identity, non-ADC3 raw sequences identical PASS')
a=read('control','exchange.csv');b=read('pulse','exchange.csv');assert len(a)==len(b)==446
changes=[];patterns=collections.Counter()
for i,(x,y) in enumerate(zip(a,b)):
 xx,yy=bytes.fromhex(x['data_hex']),bytes.fromhex(y['data_hex']);assert len(xx)==len(yy);assert x['word_le_raw']==y['word_le_raw'];assert x['low3']==y['low3']
 if xx!=yy:
  pat=tuple(u^v for u,v in zip(xx,yy));patterns[pat]+=1;changes.append([i,x['ack_cycle'],y['ack_cycle'],x['data_hex'],y['data_hex'],x['word_le_raw'],x['ram4649'],y['ram4649'],x['ram4006'],y['ram4006']])
assert patterns=={(0,0,16,0,0):89,(0,212,16,0,0):23}
assert [r[0] for r in changes]==list(range(222,334))
with (p/'frame_delta.csv').open('w',newline='') as f:
 q=csv.writer(f);q.writerow(['ordinal0','control_ack','pulse_ack','control_frame','pulse_frame','word_raw','control_4649','pulse_4649','control_4006','pulse_4006']);q.writerows(changes)
print('446 frames, 112 differences, words and low3 identical PASS')
print('observer file comparisons',comparisons,'executed instructions',steps)
