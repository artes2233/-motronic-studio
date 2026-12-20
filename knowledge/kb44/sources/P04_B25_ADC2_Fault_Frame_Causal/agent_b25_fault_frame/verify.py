import sys

from pathlib import Path
import csv, json
p=Path(sys.argv[1]) if len(sys.argv)>1 else Path('agent_b25_fault_frame')
N=lambda r,k:int(r[k])
T={'control':1540942406,'target':1540942426}
E={'control':1817,'target':2001}
a={}
def rows(k,type=None):
 return list(csv.DictReader((p/(k+'.csv'+('' if type is None else '.'+type+'.csv'))).open(),delimiter=';'))
for k in ('control','target'):
 if not (p/(k+'.log')).stat().st_size:print(k,'pending');continue
 log=(p/(k+'.log')).read_text()
 assert all(s in log for s in ('steps=117000000','resets=0','wd=0','HSI_lost=0','HSO_overwrite=0','ROM_check=PASS'))
 chain=rows(k,'chain'); src=rows(k);frames=rows(k,'frames');bus=rows(k,'bus6040')
 prev=lambda pc,upto:[r for r in chain if r['pc']==pc and N(r,'cycle')<upto][-1]
 nx=lambda pc,start:next(r for r in chain if r['pc']==pc and N(r,'cycle')>start)
 t=T[k];want=E[k]; pub,=[r for r in chain if r['pc']=='e4d5' and N(r,'cycle')==t]
 assert N(pub,'post_44d8')==want
 mul=prev('e40b',t); sh=prev('e418',t); f=prev('e49c',t); ad=prev('e4bc',t); mode=prev('e42a',t)
 product=N(mul,'pre_42')*N(mul,'pre_44e2')
 e=N(mul,'pre_464e'); shft=(-e)&31; scaled=min(65535,product>>shft)
 pr=N(mul,'post_38')+65536*N(mul,'post_3a')
 assert pr==product and N(sh,'post_38')+65536*N(sh,'post_3a')==product>>shft
 assert N(f,'pre_411a')==32768 and N(ad,'pre_455a')==0 and N(f,'pre_42')==N(ad,'post_42')==N(pub,'pre_42')==want
 lo=nx('e4ff',t); hi=nx('e61d',t)
 assert N(lo,'post_38')&255==want&255
 assert N(hi,'post_42')&255==want>>8
 ack=next(r for r in frames if N(r,'ack')>t)
 assert N(ack,'ack')>=N(hi,'cycle') and N(ack,'word44d8')==want
 wire=bytes.fromhex(ack['frame']); assert int.from_bytes(wire[3:5],'little')==want
 stop=N(nx('e40b',t),'cycle') if any(r['pc']=='e40b' and N(r,'cycle')>t for r in chain) else t+6000
 strb=[r for r in bus if t<N(r,'cycle')<stop and r['pc'] in ('e504','e509','e622','e627')]
 assert [r['pc'] for r in strb]==['e504','e509','e622','e627']
 assert [int(r['byte'],16) for r in strb]==[want&255]*2+[want>>8]*2
 cm1,cm2=[r for r in bus if r['pc'] in ('e3fc','e401') and N(r,'cycle')<t][-2:]
 assert (cm1['pc'],cm2['pc'])==('e3fc','e401') and int(cm1['byte'],16)==int(cm2['byte'],16)==wire[2]
 lastfac=prev('c6c9',N(mul,'cycle')); cfearlier=prev('c6a5',N(mul,'cycle'))
 q=int(lastfac['pre_44de'])+max(-32768,min(32767,N(cfearlier,'pre_44ea')-32768+((N(cfearlier,'pre_4114')+32768)%65536)-32768))
 assert N(lastfac,'post_1c')+65536*N(lastfac,'post_1e')==min(65535,max(0,q))*N(lastfac,'pre_44d4')
 assert q=={'control':22322,'target':24576}[k]
 assert N(mul,'pre_42')==2739 and (N(mul,'pre_44ce'),N(mul,'pre_44d0'),N(mul,'pre_d2'))==(2739,2739,54)
 assert (N(mul,'pre_44d4'),N(mul,'pre_44de'),N(mul,'pre_4114'),N(mul,'pre_4116'))==(63848,24576,0,65533)
 assert mode['next']=='e49c' and scaled==want and not (wire[2]&64)
 nr,old,new={'control':('ced9',30500,30514),'target':('cec0',30500,32768)}[k]
 wr=prev(nr,N(lastfac,'cycle'));assert (N(wr,'pre_44ea'),N(wr,'post_44ea'))==(old,new)
 if k=='target':
  assert N(wr,'pre_b6')==2 and N(wr,'pre_bd')==4 and N(wr,'cycle')==1540898522
  assert N(nx('a6cd',N(wr,'cycle')),'cycle')==1540920848
 keys=('44cc','44ce','44d0','44d4','44de','44ea','4114','4116','411a','455a','bd','b6','b8','4006','d2','463f','4663')
 a[k]=dict(raw=want,ack=ack,cmd=wire[2],cut=bool(wire[2]&64),pub=t,multiply=N(mul,'cycle'),mul_base=N(mul,'pre_42'),mant=N(mul,'pre_44e2'),exp=e,product=product,scaled=scaled,after_indexing=N(f,'pre_42'),b8gate=mode['next'],q=q,stage={key:N(mul,'pre_'+key) for key in keys},pretransport=lastfac['cycle'],c6a5=cfearlier['cycle'],last_flags=[(r['cycle'],r['pc'],r['pre_bd'],r['post_bd']) for r in chain if N(r,'cycle')<t and r['pre_bd']!=r['post_bd']],last_44ea_writers=[(r['cycle'],r['pc'],r['pre_44ea'],r['post_44ea']) for r in chain if N(r,'cycle')<t and r['pre_44ea']!=r['post_44ea']],last_44de_writers=[(r['cycle'],r['pc'],r['pre_44de'],r['post_44de']) for r in chain if N(r,'cycle')<t and r['pre_44de']!=r['post_44de']])
print(json.dumps(a,indent=2))

