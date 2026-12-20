from pathlib import Path
import csv,re,json
p=Path(__file__).resolve().parent
root=p.parent.parent
roms={'b20':'stock25/b20/7951.bin','b25':'stock25/b25/7951.bin','cfaf':'temp_audit/7951.bin'}
out={}
def axis(b,a,v):
 n=b[a+1];d=b[a+2:a+2+n];nodes=[256-sum(d[i:]) for i in range(n)]
 if v<=nodes[0]:return (0,0,0,1)
 if v>=nodes[-1]:return (n-1,n-1,0,1)
 j=next(i for i in range(n-1) if nodes[i]<=v<nodes[i+1])
 return j,j+1,v-nodes[j],nodes[j+1]-nodes[j]
def blend(a,b,n,d):
 v=(b-a)*n
 return a+abs(v)//d*(-1 if v<0 else 1)
for name,path in roms.items():
 raw=(root/path).read_bytes();b=bytes(32768)+raw
 w=lambda a:int.from_bytes(b[a:a+2],'little')
 assert b[0xc160:0xc172]==bytes.fromhex('9b010f4000df2571fcb6888c1cd1059102b6')
 mapper={a:w(0xf8ce+(w(a)&255)) for a in (0x8210,0x8212,0x8214,0x8216,0x8218,0x821a,0x821c)}
 assert mapper=={0x8210:0xf00d,0x8212:0xf027,0x8214:0xf01b,0x8216:0xf043,0x8218:0xf077,0x821a:0xf085,0x821c:0xf08f}
 def calc(h,vals):
  j,k,n,d=axis(b,h,vals[b[h]]);x=h+2+b[h+1]
  if h not in (0xf027,0xf043):return blend(b[x+j]*256,b[x+k]*256,n,d)
  i,l,t,s=axis(b,x,vals[b[x]]);body=x+2+b[x+1];w=b[x+1]
  def row(r):return blend(b[body+r*w+i]*256,b[body+r*w+l]*256,t,s)
  return blend(row(j),row(k),n,d)
 with (p/(name+'.csv')).open() as f:
  data=list(csv.DictReader(f))
 for row in data:
  f,d4,cd,d3,st,ab,v,a,z,aq,zq,ex,ob,period,steps=map(int,row.values())
  expected=(0x8218,0x821a if ab>=v else 0x821c) if f&2 else (0x8214,0x8216) if st else (0x8210,0x8212)
  assert (a,z)==expected
  vals={0xd4:d4,0xcd:cd,0xd3:d3,0xd2:d3^91,0x1c:abs(ab-v)}
  assert aq==calc(mapper[a],vals) and zq==calc(mapper[z],vals)
  assert ex==ob==min(65535,((aq*zq)>>16)+(0 if not(f&2) and st else 32768)) and period==0x13f7
 log=(p/(name+'.log')).read_text()
 pn,ps=map(int,re.search(r'mode_producer_cases=(\d+) mode_producer_steps=(\d+)',log).groups())
 n,ins,mx=map(int,re.search(r'cases=(\d+) instructions=(\d+) max_mode_product_hi=(\d+)',log).groups())
 assert pn==540 and ps==2460 and n==11264
 assert mx==({'b20':26642,'b25':26026,'cfaf':26026}[name])
 counts=dict((k,int(v)) for k,v in (l.split('=') for l in log.splitlines()[2:]))
 assert counts==dict(clear_449a_zero=2048,clear_449a_nonzero=3584,**{'b6.1_negative':2304,'b6.1_nonnegative':3328})
 out[name]=dict(map_cases=n,producer_cases=pn,instructions=ins+ps,trace_rows=len(data),max_b6_1_product_hi=mx,counts=counts)
t={k:sum(r[k] for r in out.values()) for k in ('map_cases','producer_cases','instructions','trace_rows')}
(p/'report.json').write_text(json.dumps({'roms':out,'total':t},indent=2)+'\n')
print(t)
