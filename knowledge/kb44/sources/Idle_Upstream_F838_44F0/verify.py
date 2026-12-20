from pathlib import Path
import csv,collections,json
p=Path(__file__).resolve().parent
root=p.parent
reports={}
def ilerp(a,b,ax):
 i,f,d=ax
 v=(b-a)*f
 return a+(abs(v)//d)*(1 if v>=0 else -1)
def axis(h,x):
 n=h[1];v=256-sum(h[2:2+n])
 if x<=v:return 0,0,1
 for i,d in enumerate(h[2:n+1]):
  if x<v+d:return i,x-v,d
  v+=d
 return n-1,0,1
for n in ['b20','b25','cfaf']:
 d=p/f'native_{n}';ref=root/f'coord51/final/{n}'
 rom=(root/('temp_audit' if n=='cfaf' else 'stock25/'+n)/'7951.bin').read_bytes()
 for fn in ref.iterdir(): assert (d/fn.name).read_bytes()==fn.read_bytes(),fn
 t=rom[0x7838:]; y=t[10:]; body=t[20:]
 def lut(cd,d2):
  a,b=axis(t,cd),axis(y,d2)
  def row(i):
   return ilerp(body[8*i+b[0]]*256,body[8*i+min(b[0]+1,7)]*256,b)
  return ilerp(row(a[0]),row(min(a[0]+1,7)),a)>>8
 expected={'b86f':('b872','b87b'),'b880':('b885',),'cffc':('d001',),'d00d':('d00f',),'d007':('d00c',),'d018':('d01d',),'cd8f':('cd94',),'ce63':('ce68',),'cef6':('cefb',),'cfbd':('cfc2',),'cfde':('cfe3',)}
 cnt=collections.Counter();irq=collections.Counter(); mapin=None;acc=None;nonzero=collections.Counter();bus_data=[]
 for rr in csv.DictReader((d/'idle_upstream.csv').open(),delimiter=';'):
  pc,nxt=rr['pc'],rr['next']
  if nxt not in expected[pc]:
   assert nxt in ('8001','8009','800d','8015'),(pc,nxt)
   irq[nxt]+=1;continue
  r={k:int(v) for k,v in rr.items() if k not in ('pc','next')};cnt[pc]+=1
  if pc=='b86f':
   assert mapin is None;mapin=r
  elif pc=='b880':
   assert mapin
   ex=rom[0x6ad8] if mapin['b6']&2 else lut(mapin['cd'],mapin['d2'])
   assert r['ram46d0_after']==r['r49']==ex
   nonzero['ram46d0']+=bool(ex);mapin=None
  elif pc in ('cffc','d00d'):
   assert acc is None
   x,k=r['ram44f0'],r['r1c']
   acc=(min(x+k,65535) if pc=='cffc' else (max(x-k,0) if k else 0))
   nonzero['integrator_old']+=bool(x);nonzero['integrator_k']+=bool(k)
  elif pc in ('d007','d018'):
   assert acc is not None and r['ram44f0_after']==r['r1c']==acc
   nonzero['integrator_new']+=bool(acc);acc=None
  elif pc=='cd8f':assert not r['ram44f0_after']
  elif pc in ('ce63','cef6'):
   assert r['ram44f0_after']==(r['ram44f0']>>8)*r['ram44ef']
   nonzero['decay_output']+=bool(r['ram44f0_after'])
  elif pc=='cfbd':
   q=((r['ram44f0']>>8)*r['ram46d0'])>>8
   ex=q if not(r['b6']&8) and q>=max(rom[0x6ad7],5) else 0
   assert r['ram46d1_after']==ex;nonzero['ram46d1']+=bool(ex)
  elif pc=='cfde':
   assert r['r1c']&255==r['ram46d1'];bus_data.append(r['r1c']&255)
 assert mapin is None and acc is None
 bus=list(csv.DictReader((d/'bus.csv').open(),delimiter=';'))
 writes=[int(x['byte_hex'],16) for x in bus if x['rw']=='W' and x['address_hex']=='6002' and x['pc_hex']=='cfde']
 assert writes==bus_data
 p6005=[(x['pc_hex'],int(x['byte_hex'],16)) for x in bus if x['rw']=='W' and x['address_hex']=='6005']
 assert p6005==[('867d',0)]
 reports[n]={'counts':dict(cnt),'nonzero':dict(nonzero),'irq_deferrals':dict(irq),'baseline_files':len(list(ref.iterdir())),'6002_cfde_matches':len(writes),'6005':p6005}
(p/'report.json').write_text(json.dumps(reports,indent=2)+'\n')
print(json.dumps(reports,indent=2))
