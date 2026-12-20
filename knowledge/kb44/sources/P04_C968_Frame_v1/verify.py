from pathlib import Path
from csv import DictReader
p=Path(__file__).resolve().parent
def read(k,f):
 with (p/k/f).open() as i:return list(DictReader(i,delimiter=';'))
def n(r,k):return int(r[k])
for k,t,old,base,exp,x,y,fb,fa in [('b20',1186912280,1280,6302,241,6356,6615,'450600d418','452f01d719'),('b25',1832194014,1024,3334,240,3234,3338,'760603a20c','762f040a0d')]:
 r=read(k,'lifecycle.csv'); b=read(k,'framebus.csv'); f=read(k,'exchange.csv')
 by=lambda pc:[z for z in r if z['pc']==pc]
 c,=[z for z in by('c968') if n(z,'cycle')==t]; assert n(c,'w4114_before')==65536-old and n(c,'w4114_after')==0
 prev=[z for z in by('e40b') if n(z,'cycle')<t][-1]; nxt=[z for z in by('e40b') if n(z,'cycle')>t][0]
 for m,expected,frame,ez,d in [(prev,x,fb,exp,old),(nxt,y,fa,241,0)]:
  tc=n(m,'cycle'); q=[z for z in by('c6c9') if n(z,'cycle')<tc][-1]; g=n(q,'w44d4'); prod=(32768-d)*g; sh=32-prod.bit_length(); assert n(q,'r20_before')==32768-d and n(q,'w44de_before')==32768 and n(q,'w44ea')==32768
  mant=(prod<<sh)>>16; exponent=(n(q,'b464a')-sh+1)&255
  assert (mant,exponent)==(n(m,'w44e2_before'),n(m,'u464e')) and exponent==ez and n(m,'r42_before')==base
  assert n(m,'r38_after')+65536*n(m,'r3a_after')==base*mant and (base*mant>>((-ez)&31))==expected
  a=next(z for z in by('e4d5') if n(z,'cycle')>tc); u=n(a,'cycle'); assert n(a,'w44d8')==expected
  z=next(z for z in f if n(z,'ack_cycle')>u and z['length']=='5'); assert z['data_hex']==frame and n(z,'word_le_raw')==expected
  w=[z for z in b if u<n(z,'cycle')<n(next(e for e in by('e40b') if n(e,'cycle')>tc),'cycle') and z['pc'] in ('e504','e509','e622','e627')]
  assert [z['pc'] for z in w]==['e504','e509','e622','e627'] and [int(z['byte'],16) for z in w]==[expected&255]*2+[expected>>8]*2
 print(k,x,y,fa,'PASS')
