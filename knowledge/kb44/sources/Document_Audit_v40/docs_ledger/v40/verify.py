import csv,gzip,collections,hashlib,json
from pathlib import Path
p=Path(__file__).resolve().parent
root=p.parent.parent
roms={'b20':'stock25/b20/7951.bin','b25':'stock25/b25/7951.bin','cfaf':'temp_audit/7951.bin'}
out={}
for name,rom in roms.items():
 raw=(root/rom).read_bytes()
 tbl=raw[0x6efc:0x6f1c]
 assert tbl[:2]==bytes((0x27,15))
 nodes=[256-sum(tbl[2+i:17]) for i in range(15)]
 values=list(tbl[17:32])
 assert nodes==[15,20,25,34,50,79,111,159,201,227,240,246,250,251,252]
 assert values==[255,237,224,207,183,156,134,106,80,58,40,28,15,9,0]
 def q(x):
  if x<=nodes[0]:return values[0]*256
  if x>=nodes[-1]:return values[-1]*256
  i=next(i for i in range(14) if nodes[i]<=x<nodes[i+1])
  num=256*(values[i+1]-values[i])*(x-nodes[i]);den=nodes[i+1]-nodes[i]
  return 256*values[i] + ((-1 if num<0 else 1)*(abs(num)//den))
 assert list(raw[0x6bcd:0x6bd4])==[251,18,64,217,251,18,144] # R6A=eafe+cf..d5
 with gzip.open(p/(name+'.csv.gz'),'rt') as f:
  cnt=collections.Counter(); total=0;keys=set()
  for r in csv.DictReader(f):
   k,x,y,fl,oi,oe,qi,qe,mi,me,a,b,n=map(int,list(r.values())[:-2])
   path=set(r['pcs'].split()); total+=int(r['steps'])
   assert (k,x,y,fl) not in keys
   keys.add((k,x,y,fl))
   assert mi==qi==q(x) and me==qe==q(y)
   ai,ae=qi>>8,qe>>8
   if k:
    assert y==(x*53+17)&255 and fl==0 and (a,b,n)==(ai,ae,255)
    cnt['startup']+=1
   else:
    i=ai>251 or ai<18 and bool(fl&0x22)
    ia=144 if i else ai
    e=ae>251 or ae<18 and bool(fl&0x41 or (not i and ia>64))
    eb=(217 if fl&0x80 else ia) if e else ae
    assert (a,b,n)==(ia,eb,(fl&~3)|2*i|e)
    assert ('9136' in path)==i and ('919c' in path)==e and ('91a2' in path)==(e and bool(fl&128))
    cnt['runtime']+=1;cnt['iat_sub']+=i;cnt['ect_sub']+=e;cnt['ect_fixed217']+=e and bool(fl&128)
 assert len(keys)==11008 and cnt['startup']==256 and cnt['runtime']==10752
 assert len({f for k,x,y,f in keys if not k})==32
 out[name]={'samples':len(keys),'instructions':total,'counts':cnt,'table_sha256':hashlib.sha256(tbl).hexdigest(),'axis_nodes':nodes,'map_values':values}
 assert out[name]==out['b20']
sumry={'inputs':out,'samples':sum(r['samples'] for r in out.values()),'instructions':sum(r['instructions'] for r in out.values())}
(p/'report.json').write_text(json.dumps(sumry,indent=2)+'\n')
print(sumry)
