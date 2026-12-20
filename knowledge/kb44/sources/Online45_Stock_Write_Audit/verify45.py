"""Offline evidence verifier. Files are captured VM states, never hardware."""
import csv,json,pathlib,sys
r=pathlib.Path(sys.argv[1] if len(sys.argv)>1 else '.')
def rows(p):
 with p.open() as f:return list(csv.DictReader(f,delimiter=';'))
out={}
for v in ('b20','b25','cfaf'):
 lines=(r/(v+'.csv')).read_text().splitlines()
 tests={};pcs={};writes={};res={}
 for line in lines:
  k,i,*d=line.split(';')
  if k=='C':tests[int(i)]=tuple(map(int,d))
  if k=='R':res[int(i)]=list(map(lambda x:int(x,16),d))
  if k=='I':pcs.setdefault(int(i),[]).append(int(d[0],16))
  if k=='W':writes.setdefault(int(i,16),[]).append(tuple(map(lambda x:int(x,16),d)))
 assert len(tests)==len(res)==40
 for i,(cmd,rpm,c7,s) in tests.items():
  pp=pcs[i]; ww=set(writes.get(i,[])); pc,mode,end,selector,b1,b2,_,dtc=res[i]
  if cmd==2:
   assert 0x2609 in pp and 0x26bc in pp
   expected=([(0x5ffe,0x96)] if s in (1,4) else [(0x5ffd,0x96),(0x5ffe,0x69)] if s==3 else []) if c7 and (not rpm or s==4) else []
   assert {(a,val) for p,a,val in ww if p==0x282b}==set(expected)
   assert [b1,b2]==[dict(expected).get(0x5ffd,0x5a),dict(expected).get(0x5ffe,0xa5)]
   if s in (5,6) and c7 and not rpm: assert mode==3 and not expected # ACK mode, no change
  elif cmd==4:
   assert 0x265d in pp and (0x266e in pp)==(not rpm)
   assert selector==(not rpm)
  elif cmd==5:
   assert 0x396b in pp and 0x397c in pp and end==0x4012 and dtc==0
  elif cmd==12:
   assert 0x261f in pp and (mode==0xa)==(not rpm) and (0x2628 in pp)==(not rpm)
 for name in ('moving_model','stopped_model','gate_override_model'):
  base=r/'capture'/(v+'_'+name)
  obs=rows(base/'snapshot_read.csv'); summary=(base/'summary.txt').read_text(); dbg=(base/'diag.txt').read_text()
  if name=='moving_model':
   assert [int(o['reply'],16) for o in obs]==[0xfd,0xa,0xfd]
   assert obs[1]['data_hex'].split()==['4'] and obs[-1]['data_hex']==obs[0]['data_hex']
   assert 'AUDIT,26c3,1,0,' in dbg and 'CANARY,282b' not in dbg
  if name=='stopped_model':
   assert not obs and 'status=reset_fail' in summary
  if name=='gate_override_model':
   assert [int(o['reply'],16) for o in obs]==[0xfd,9,0xfd]
   assert obs[0]['data_hex'].split()==['0','0'] and obs[2]['data_hex'].split()==['0','96']
   assert dbg.count('MODEL_GATE_ONLY,26bc,')==1
   assert 'CANARY,282b,5ffe,96' in dbg and 'software_resets=0' in summary
  out.setdefault(v,{})[name]=[o['reply']+':'+o['data_hex'].strip() for o in obs]
 out[v]['isolated_trials']=len(tests)
print(json.dumps(out,indent=2))
