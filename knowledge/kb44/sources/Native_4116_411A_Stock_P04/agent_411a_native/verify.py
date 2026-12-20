from pathlib import Path
import csv, json
p=Path(__file__).resolve().parent
report=json.loads((p/'evidence/report.json').read_text())
for v,t0,t1,tmag in [
 ('b25',1540901584,1540901906,1547622570),
 ('cfaf',1540903072,1540904300,1547628602)]:
 r=report['passive-'+v]
 assert r['r68_end']=='ea00'
 assert r['coverage']['cc15']==540 and r['coverage']['cc6d']==48 and r['coverage']['cc8d']==0 and r['coverage']['cc9e']==0
 assert r['ranges']['w410e']==[-1792,0] and r['ranges']['w4114']==[0,0] and r['ranges']['w4116']==[-249,0]
 assert r['ranges']['w4118']==[0,0] and r['ranges']['w411a']==[0,0x8004]
 src=list(csv.DictReader((p/'evidence'/f'passive-{v}.transitions.csv').open(),delimiter=';'))
 a=0;n=0; zs=[]
 for x in src:
  if x['pc']=='cc6d':
   diff=(int(x['w410e'])-int(x['w4114']))&65535
   increment=(diff>>8)-256*(diff>=32768)
   a=(a+increment)&65535
   assert int(x['w4116'])==a and int(x['w4302'])%256==6 and int(x['c2'])==1
   n+=1
   zs.append(int(x['cycle']))
 assert n==48 and zs[0]==t0
 vals=[(int(x['cycle']),int(x['w411a'])) for x in src if x['pc']=='cce4']
 assert vals[:2]==[(t1,0x8000),(tmag,0x8001)]
 assert 'wd=0 ' in r['summary'] and 'HSI_lost=0 ' in r['summary']
 summ=(p/'evidence'/f'passive-{v}.summary.txt').read_text()
 assert 'software_resets=0' in summ and 'ROM_check=PASS' in summ
 print(v,'PASS 48 native updates; sign-only precedes nonzero magnitude; final 4116=-249, 411A=8004')
for v in ('b20','b25','cfaf'):
 assert 'eligible out of 256: 0' in (p/'evidence'/f'{v}.zone.log').read_text()
print('Closed [02,02) control passes; stock 4118 route rejected in all three inputs.')
