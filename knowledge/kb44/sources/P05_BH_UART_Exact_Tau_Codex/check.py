"""Verify the RX clock independently from the TX clock for both peers."""
import csv,json,sys
from pathlib import Path
from collections import defaultdict
p=Path(sys.argv[1])
def rows(n):return list(csv.DictReader((p/n).open(),delimiter=';'))
def need(v,msg):
    if not v:raise ValueError(msg)
w=rows('wire.csv');s=rows('serial.csv');cl=rows('client.csv');sn=rows('snapshot_read.csv')
h=lambda x:int(x,16)
out=[int(r['sent']) for r in w]
tx=[r for r in s if r['addr']=='7']
need(len(tx)==len(w)==29,'SBUF/frames')
prestop=precenter=0
for t,r in zip(tx,w):
    start,cut,data=map(int,(r['start'],r['cut'],r['sent']))
    need(3*int(t['cycle'])==start and h(t['value'])==data and t['con_before']=='11' and t['baud_before']=='8013','SBUF')
    switches=[e for e in s if 3*int(e['cycle'])==cut and e['addr']=='11' and e['value']=='1b' and e['con_before']=='11' and e['busy_before']=='1']
    need(len(switches)==1,'abort')
    def level(i):
        at=(2*i+1)*1250
        if start+at>=cut:return 1
        j=at//2560
        return 0 if not j else ((data>>(j-1))&1) if j<=8 else 1
    need(level(0)==0 and level(9)==1 and sum(level(i+1)<<i for i in range(8))==data==int(r['decoded']),'tester byte/stop')
    prestop+=cut<start+23040;precenter+=cut<start+23750
T=[h(r['data']) for r in cl if r['event']=='TX']
need(T==[h(r['data']) for r in cl if r['event']=='RX'],'all incoming bytes')
need(len(sn)==1 and sn[0]['seq']=='3' and sn[0]['address']=='842' and sn[0]['command']=='1' and sn[0]['reply']=='fe','reply')
data=list(map(h,sn[0]['data_hex'].split()));need(data==[0,194],'payload')
inv=lambda a:[x^255 for x in a]
ident=out[3:3+out[3]+1];need(ident[1:3]==[1,246] and ident[-1]==3,'identity')
req=[6,2,1,2,8,66,3];ans=[5,3,254,*data,3]
need(out==[85,0,129]+ident+inv(req[:-1])+ans and T==[126]+inv(ident[:-1])+req+inv(ans[:-1]),'complete transcript/complements')
samples=defaultdict(list);ri=[];ti=[]
for k,start,i,at,seen,v,flags in csv.reader((p/'lattice.csv').open()):
    start,i,at,seen,v,flags=map(int,(start,i,at,seen,v,flags))
    if k=='sample':samples[start].append((i,at,seen,v,flags))
    elif k=='RI':
        need(at==start+24320 and 0<=seen-at<6 and v&64 and flags&64,'RI/IRQ')
        ri.append((start,i))
    elif k=='TI':
        need(at==start+21760 and 0<=seen-at and v&32 and flags&64,'TI/IRQ')
        ti.append((start,i,seen-at))
need([(int(r['start']),int(r['sent'])) for r in w]==[(t,i) for t,i,_ in ti],'TI sequence')
need(ri==[(int(r['cycle']),h(r['data'])) for r in cl if r['event']=='TX'],'RI sequence')
for start,data in ri:
    bits=[0]+[(data>>j)&1 for j in range(8)]+[0,1]
    need(len(samples[start])==11,'missing RX sample')
    for j,(i,at,seen,level,con) in enumerate(samples[start]):
        need(j==i and at==start+(0 if i==0 else (2*i+1)*1280) and 0<=seen-at<6 and level==bits[(at-start)//2500] and con==27,'ECU receive sample')
summary=(p/'summary.txt').read_text()
need(all(k in summary for k in ['status=client_done','wd=0','overruns=0','collisions=0','HSI_lost=0','software_resets=0','ROM_check=PASS']),'native summary')
print(json.dumps(dict(status="PASS",ECU_TX=len(out),tester_TX=len(T),RI=len(ri),TI=len(ti),stop_samples=len(ri)+len(ti),cut_before_ECU_stop=prestop,cut_before_tester_stop_center=precenter,TI_endstep_lag_tau=[min(x[2] for x in ti),max(x[2] for x in ti)],native=summary.splitlines()[0]),indent=2))
