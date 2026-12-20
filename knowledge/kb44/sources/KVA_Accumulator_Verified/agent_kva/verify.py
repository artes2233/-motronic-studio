import csv,collections,json,hashlib
from pathlib import Path
p=Path(__file__).resolve().parent
root=p.parent
out={}
for n in ('b20','b25','cfaf'):
 r=p/n; baseline=root/'coord51'/'final'/n
 rom=(root/('temp_audit/7951.bin' if n=='cfaf' else f'stock25/{n}/7951.bin')).read_bytes()
 eq=0
 for q in baseline.iterdir():
  v=r/q.name
  assert v.read_bytes()==q.read_bytes(),(n,q.name)
  eq+=1
 rr=csv.DictReader((r/'kva.csv').open(),delimiter=';')
 state=None
 stats=collections.Counter()
 save=[]
 port=[]
 for d in rr:
  pc=d.pop('pc'); d={k:int(v) for k,v in d.items()}
  if pc=='e513':
   if state is not None:
    assert all(state[k]==d[k] for k in state if k != "cycle")
    stats["identical_entry_retries"]+=1
   state=d
  elif pc=='e594':
   assert state
   a=state; state=None
   assert d['cycle']>a['cycle']
   acc=a['low']+65536*a['high'];t=0
   if a['b6']&8: stats['blocked']+=1
   elif a['b6']&4:
    x=a['r42'];t=6*(x if x<32768 else x-65536);stats['signed6']+=1
   elif a['pin'] or not(a['mask']&rom[0x176+a['slot']]):
    q=min(65535,240_000_000//a['rpm']) if a['rpm'] else 65535
    t=min(a['r42'],q);stats['normal']+=1
   else:stats['cut']+=1
   raw=acc+t
   s=raw&0xffffffff
   q=min(255,s//256) if a['emit'] and not (a['b6']&8) else 0
   residual=s-256*q
   assert d['emit']==0
   assert (d['low']+65536*d['high'],d['portion'])==(residual,q),(n,a,d,t,q,residual)
   stats['runtime_cases']+=1
   stats['R42_differs_44D8']+=a['r42']!=a['w44d8']
   stats['saturation']+=s>>8>255 and bool(a['emit'] and not(a['b6']&8))
   stats['acc_wrap']+=not (0<=raw<=0xffffffff)
   stats['portions']+=q>0
   if len(save)<8 or a['r42']!=a['w44d8']:save.append({**a,'term':t,'expected_q':q,'expected_residual':residual})
  elif pc=='df4a':
   assert d['portion']>0
   port.append(d['portion']-1)
 assert state is None
 bus=csv.DictReader((r/'bus.csv').open(),delimiter=';')
 bw=[int(x['byte_hex'],16) for x in bus if (x['pc_hex'],x['rw'],x['address_hex'])==('df4a','W','6009')]
 assert port==bw, (n,port[:5],bw[:5])
 stats['port_writes']=len(port);stats['baseline_identical']=eq
 out[n]=dict(stats)
 (p/f'{n}.native_excerpt.json').write_text(json.dumps(save,indent=2)+'\n')
print(json.dumps(out,indent=2)); (p/'native_summary.json').write_text(json.dumps(out,indent=2)+'\n')
