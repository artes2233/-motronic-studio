import csv, hashlib, json
from pathlib import Path
p=Path(__file__).resolve().parent
sha=lambda f:hashlib.sha256((p/f).read_bytes()).hexdigest()
expected={'cfaf.bin':'7eba438b820cc14dc31d2b2c44b36c021353f3b859ebb3239bb928cafa862f35','mask.bin':'5923ed1baf97bf52dcd9b01f62e9414239412af846ad310ae63c539a473e61b8','core58.inc':'9b187a44bfdc9a9ef85ead280b9c55b713756470071bd056a277cbcff9e7c963','control.events':'260d598c76baee4a84d53fa7897d0c3546cb818acd26062a43849adde2dd3582'}
for f,h in expected.items(): assert sha(f)==h,(f,sha(f))
read=lambda f:list(csv.DictReader((p/f).open(),delimiter=';'))
n=lambda x,k:int(x[k]); t=lambda x:n(x,'cycle')
start=1551000000; stop=1551500000
assert (p/'fault.events').read_text().splitlines()==sorted((p/'control.events').read_text().splitlines()+[f'{start};ADC;2;1000',f'{stop};ADC;2;333'],key=lambda x:int(x.split(';')[0]))
result={}; prefix={}
for name in ['fault','control']:
 log=(p/(name+'.log')).read_text()
 for s in ['resets=0','wd=0','HSI_lost=0','HSO_overwrite=0','ROM_check=PASS']: assert s in log
 r=read(name+'.csv'); c=read(name+'.csv.chain.csv'); f=read(name+'.csv.frames.csv'); b=read(name+'.csv.bus6040.csv')
 prefix[name]=([x for x in r if t(x)<start],[x for x in c if t(x)<start],[x for x in b if t(x)<start],[x for x in f if int(x['ack'])<start])
 gates=[x for x in r if x['pc']=='cb8a']; updates=[x for x in r if x['pc']=='cc6d']; assert all(x['next']==('cbb0' if n(x,'oldbd')&1 else 'cb8d') for x in gates); assert not any(n(x,'oldbd')&1 for x in updates)
 pub=[x for x in c if x['pc']=='e4d5']; assert len(pub)==len(f)==29
 records=[]
 for x,y in zip(pub,f):
  pt=t(x); ack=n(y,'ack'); assert pt<ack
  prev=lambda pc:[z for z in c if z['pc']==pc and t(z)<pt][-1]
  mul=prev('e40b'); sh=prev('e418'); load=prev('e49f'); mag=prev('e4b2'); sub=prev('e4b5'); product=n(mul,'pre_42')*n(mul,'pre_44e2'); shift=(-n(mul,'pre_464e'))&31
  assert n(mul,'post_38')+65536*n(mul,'post_3a')==product
  assert n(sh,'post_38')+65536*n(sh,'post_3a')==product>>shift
  raw=n(load,'pre_411a'); assert raw in (32768,32769,32770); assert n(load,'post_38')==raw
  assert n(mag,'post_38')==raw&32767; assert n(sub,'pre_42')>=raw&32767
  want=n(sub,'pre_42')-(raw&32767)
  assert n(sub,'post_42')==want==n(x,'post_44d8')==n(y,'word44d8')
  wire=bytes.fromhex(y['frame']); assert len(wire)==5 and not wire[2]&64 and int.from_bytes(wire[3:],'little')==want
  strobes=[z for z in b if pt<t(z)<ack]; assert [z['pc'] for z in strobes]==['e504','e509','e622','e627'];assert [int(z['byte'],16) for z in strobes]==[want&255]*2+[want>>8]*2
  records.append(dict(t=pt,bd=n(sub,'pre_bd')&1,raw411a=raw,before=n(sub,'pre_42'),after=want,d2=n(sub,'pre_d2'),frame=y['frame'],ack=ack))
 blocked=[x for x in records if x['bd']]; assert len(blocked)==(2 if name=='fault' else 0)
 if name=='fault': assert all(x['raw411a']==32769 and x['before']==2001 and x['after']==2000 for x in blocked)
 result[name]=dict(log=log,gate_pass=sum(x['next']=='cb8d' for x in gates),gate_skip=sum(x['next']=='cbb0' for x in gates),post_stimulus_updates=[(t(x),n(x,'old4116'),n(x,'w4116')) for x in updates if t(x)>=start],bd_transitions=[(t(x),x['pc'],n(x,'pre_bd'),n(x,'post_bd')) for x in c if (n(x,'pre_bd')^n(x,'post_bd'))&1],correction_transitions=[(t(x),x['pc'],n(x,'pre_411a'),n(x,'post_411a')) for x in c if n(x,'pre_411a')!=n(x,'post_411a')],records=records)
assert prefix['fault']==prefix['control'];assert len(result['fault']['post_stimulus_updates'])==3 and len(result['control']['post_stimulus_updates'])==4
assert result['fault']['gate_skip']==5 and result['control']['gate_skip']==0
rom=(p/'cfaf.bin').read_bytes();op={hex(a):rom[a-0x8000:a-0x8000+l].hex() for a,l in [(0xc42e,5),(0xa6ac,3),(0xa6a7,3),(0xcb8a,3),(0xcc6d,5),(0xcce4,5),(0xe49f,5),(0xe4b2,3),(0xe4b5,3),(0xe4d5,5),(0xe504,5),(0xe509,5),(0xe622,5),(0xe627,5)]}
print(json.dumps(dict(status='VERIFIED_VM',inputs={f:sha(f) for f in [*expected,'fault.events','board.inc','observe.cpp']},prefix_lengths=list(map(len,prefix['fault'])),opcodes=op,results=result),indent=2))
