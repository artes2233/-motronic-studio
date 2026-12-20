#!/usr/bin/env python3
import csv,json,hashlib,sys,bisect,collections
from pathlib import Path
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def rows(p):return list(csv.DictReader(p.open(),delimiter=';'))
def check(root,emit=None):
 b=rows(root/'consumer_bus.csv');c=rows(root/'consumer_context.csv')
 assert len(b)==6163 and len(c)==7044
 assert [int(x['tick']) for x in b]==sorted(int(x['tick']) for x in b)
 keys={(x['tick'],x['pc'],x['address'],x['access']):x for x in b}
 assert len(keys)==len(b)
 cx={(x['tick'],x['pc']):x for x in c}
 assert len(cx)==len(c)
 def access(x,a,kind):return int(keys[x['tick'],x['pc'],a,kind]['raw'])
 # Reconstruct each tracked byte from observed writes; no guessed initial state.
 mem={}; counts=collections.Counter()
 for x in b:
  a=x['address'];v=int(x['raw']);assert 0<=v<=255
  if x['access']=='W':mem[a]=v
  else:assert x['access']=='R' and mem.get(a)==v
  counts[x['access']]+=1
 A=[x for x in c if x['pc']=='9382'];P=[x for x in c if x['pc']=='93d0']
 assert len(A)==len(P)==382
 for a,p in zip(A,P):
  assert int(a['tick'])<int(p['tick'])
  assert int(a['R27_post'])==int(a['R53_pre'])==int(a['word4528'])>>8
  assert int(p['R27_pre'])==int(p['byte46CE'])==access(p,'46ce','W')==int(a['R27_post'])
  assert int(p['word452C'])==0
 W=[(i,x) for i,x in enumerate(b,2) if x['address']=='46ce' and x['access']=='W']
 wt=[int(x['tick']) for _,x in W]
 reads=[(i,x) for i,x in enumerate(b,2) if x['address']=='46ce' and x['access']=='R']
 gates=[x for x in c if x['pc']=='c932'];reload=[x for x in c if x['pc']=='c97f']
 assert len(reads)==len(gates)==len(reload)==594
 result=[]
 for (line,r),g,w in zip(reads,gates,reload):
  assert r['pc']=='c928'
  t=int(r['tick']);s=int(g['tick']);u=int(w['tick'])
  assert t<s<u
  a=cx[r['tick'],'c928'];v=int(r['raw'])
  assert v==int(a['R1E_post'])==int(g['R1E_pre'])==int(a['byte46CE'])
  assert int(g['byteF0'])==100 and v<=100 and g['next_pc']=='c945'
  assert int(w['byteEC'])==int(w['R1E_pre'])==access(w,'4534','W')==250
  j=bisect.bisect_right(wt,t)-1;assert j>=0
  wl,prev=W[j];assert int(prev['raw'])==v
  result.append({'run_id':'B25_BCF7_WARM_REPLAY_CONSUMER','rom_sha256':'57302f5be00760fae50a1a4e033a19ba7206b0709201f44d5e21f086f4536822','source_member':'consumer_bus.csv','source_sha256':sha(root/'consumer_bus.csv'),'producer_line':wl,'producer_pc':prev['pc'],'producer_tick':prev['tick'],'read_line':line,'read_pc':'C928','read_tick':t,'age_since_last_observed_write_ticks':t-int(prev['tick']),'raw_46CE':v,'compare_pc':'C932','compare_tick':s,'threshold_raw':100,'branch_next_pc':'C945','reload_pc':'C97F','reload_tick':u,'raw_4534':250,'scope':'VM_ACCESS_CALLBACK_NOT_PHYSICAL_BUS'})
 assert not any(x['pc'] in ('9394','9399','939e','93a3','93a8','93ad','93b0','93b5','93ba','93bf','93c2','93c4','93c7','93ca','93cd','c934','c93e','c947','c968') for x in c)
 if emit:
  with emit.open('w',newline='') as f:
   w=csv.DictWriter(f,fieldnames=list(result[0]));w.writeheader();w.writerows(result)
 lag=[x['age_since_last_observed_write_ticks'] for x in result]
 report={'accesses':dict(counts),'context_rows':len(c),'filter_projection_9382_93D0':len(P),'consumer_reads_C928':len(result),'read_raw_range':[min(x['raw_46CE'] for x in result),max(x['raw_46CE'] for x in result)],'write_to_read_tick_range':[min(lag),max(lag)],'gate_taken_to_C945':len(gates),'reload_4534_raw':250,'other_filter_branch':'NOT_REACHED','positive_threshold_branch':'NOT_REACHED'}
 return report
if __name__=='__main__':
 root=Path(sys.argv[1]);print(json.dumps(check(root,root/'consumer_links.csv'),indent=2))
