from pathlib import Path
import csv
p=Path(__file__).resolve().parent
targets={'control':(1125553928,0),'target':(1125551210,1),'late':(1125553928,0)}
for k,(t,bit) in targets.items():
 rows=list(csv.DictReader((p/(k+'.trace.csv')).open(),delimiter=';'))
 n=lambda r,key:int(r[key])
 rr=[r for r in rows if r['pc']=='cc33' and r['old4114']!=r['w4114']]
 assert len(rr)==1
 q=rr[0];assert (n(q,'cycle'),n(q,'old4114'),n(q,'w4114'),n(q,'new4006')&1,n(q,'newbd')&1)==(t,0,65280,bit,0)
 idx=rows.index(q)
 prev=next(r for r in reversed(rows[:idx]) if r['pc']=='cc2e');assert (n(prev,'old44de'),n(prev,'w44de'))==(24576,24832)
 post=next(r for r in rows[idx+1:] if r['pc']=='cc38');assert (n(post,'old4112'),n(post,'w4112'))==(32768,0)
 e=next(r for r in rows[idx+1:] if r['pc']=='e4d5'); assert n(e,'w44d8')==1858
 log=(p/(k+'.log')).read_text().splitlines()[0]
 assert all(s in log for s in ['steps=84000000','resets=0','wd=0','HSI_lost=0','HSO_overwrite=0'])
 print(k,t,bit,'44D8=1858 PASS')
