from pathlib import Path
import csv,json
from fractions import Fraction
r={}
for d in ['bh_uart_timing1645','bh_uart_ti1649']:
 a=list(csv.DictReader(open(d+'/b25/wire.csv'),delimiter=';'));q={}
 for period in [Fraction(853),Fraction(2500,3)]:
  bad=before_stop_center=before_stop=before_lastcenter=0
  for z in a:
   start,bit,cut,sent,idle=map(int,(z['start'],z['bit'],z['cut'],z['sent'],z['idle_after_cut']))
   def v(i):
    t=start+(Fraction(i)+Fraction(1,2))*period
    if cut and t>=cut:return idle
    pos=int((t-start)//bit)
    return 0 if pos==0 else 1 if pos>=9 else sent>>(pos-1)&1
   b=sum(v(i)<<(i-1) for i in range(1,9))
   bad+=not(b==sent and v(0)==0 and v(9)==1)
   if cut:
    before_stop_center+=cut<start+Fraction(19,2)*bit
    before_stop+=cut<start+9*bit
    before_lastcenter+=cut<=start+Fraction(17,2)*bit
  assert bad==0
  q[str(period)]={'errors':bad,'cut_before_stop_center':before_stop_center,'cut_before_stop_start':before_stop,'cut_before_last_bit_center':before_lastcenter}
 r[d]=q
assert r['bh_uart_timing1645']['853']['cut_before_stop_center']==102 and r['bh_uart_ti1649']['853']['cut_before_stop_start']==97
print(json.dumps(r,indent=2))
