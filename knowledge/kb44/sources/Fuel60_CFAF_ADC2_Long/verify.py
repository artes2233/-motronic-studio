import csv,hashlib,json,re
from pathlib import Path
p=Path(__file__).resolve().parent
sha=lambda f:hashlib.sha256((p/f).read_bytes()).hexdigest()
expected={'cfaf.bin':'7eba438b820cc14dc31d2b2c44b36c021353f3b859ebb3239bb928cafa862f35','mask.bin':'5923ed1baf97bf52dcd9b01f62e9414239412af846ad310ae63c539a473e61b8','core58.inc':'9b187a44bfdc9a9ef85ead280b9c55b713756470071bd056a277cbcff9e7c963'}
for f,h in expected.items(): assert sha(f)==h,(f,sha(f))
log=(p/'long.log').read_text()
for s in ['steps=116000000','resets=0','wd=0','HSI_lost=0','HSO_overwrite=0','ROM_check=PASS']: assert s in log
read=lambda f:list(csv.DictReader((p/f).open(),delimiter=';'))
r=read('long.csv'); c=read('long.csv.chain.csv'); frames=read('long.csv.frames.csv'); bus=read('long.csv.bus6040.csv'); short=read('short.csv'); sc=read('short.chain.csv')
n=lambda row,key:int(row[key]); t=lambda row:n(row,'cycle')
# All archived and fresh observed state rows match before the old release.
assert [x for x in r if t(x)<1540960000]==[x for x in short if t(x)<1540960000]
assert [x for x in c if t(x)<1540960000]==[x for x in sc if t(x)<1540960000]
fault=[x for x in r if x['old4006']!=x['new4006']]
assert [(x['pc'],x['old4006'],x['new4006']) for x in fault]==[('c42e','128','129'),('c42e','129','128')]
bd=[x for x in c if (n(x,'pre_bd')^n(x,'post_bd'))&1]
assert [(x['pc'],n(x,'pre_bd'),n(x,'post_bd')) for x in bd]==[('a6ac',4,5),('a6a7',7,6)]
assert t(fault[0])<t(bd[0])<t(fault[1])<t(bd[1])
gates=[x for x in r if x['pc']=='cb8a']
assert all(x['next']==('cbb0' if n(x,'oldbd')&1 else 'cb8d') for x in gates)
updates=[x for x in r if x['pc']=='cc6d']
assert len(updates)==1 and (updates[0]['old4116'],updates[0]['w4116'])==('0','65533') and t(fault[0])<t(updates[0])<t(bd[0])
pubs=[x for x in c if x['pc']=='e4d5']; assert len(pubs)==len(frames)==4
results=[]
for pub,frame in zip(pubs,frames):
 pt=t(pub); prev=lambda pc:[x for x in c if x['pc']==pc and t(x)<pt][-1]
 mul=prev('e40b'); sh=prev('e418'); product=n(mul,'pre_42')*n(mul,'pre_44e2'); shift=(-n(mul,'pre_464e'))&31
 assert n(mul,'post_38')+65536*n(mul,'post_3a')==product
 assert n(sh,'post_38')+65536*n(sh,'post_3a')==product>>shift
 want=min(65535,product>>shift); wire=bytes.fromhex(frame['frame']); ack=int(frame['ack'])
 assert pt<ack and len(wire)==5 and int.from_bytes(wire[3:],'little')==want==n(pub,'post_44d8')==int(frame['word44d8'])
 assert n(mul,'pre_42')==n(mul,'pre_44ce')==2739 and n(mul,'pre_d2')==54 and n(mul,'pre_411a')==32768 and n(mul,'pre_455a')==0
 strobes=[x for x in bus if pt<t(x)<ack]; assert [x['pc'] for x in strobes]==['e504','e509','e622','e627']
 assert [int(x['byte'],16) for x in strobes]==[want&255]*2+[want>>8]*2
 assert not wire[2]&64
 results.append(dict(pc='E4D5',clock=pt,bd=n(pub,'pre_bd'),fault=n(pub,'pre_4006'),D2=n(mul,'pre_d2'),factor=n(mul,'pre_44e2'),word=want,frame=frame['frame']))
assert [x['word'] for x in results]==[2001,2001,1818,1820]
assert [x['bd']&1 for x in results]==[0,1,1,0]
rom=(p/'cfaf.bin').read_bytes(); op={a:rom[int(a,16)-0x8000:int(a,16)-0x8000+l].hex() for a,l in [('a673',5),('a6a7',3),('a6ac',3),('cb8a',3),('c42e',5),('cc6d',5),('e40b',5),('e418',3),('e4d5',5)]}
assert op['a6ac']=='9101bd' and op['a6a7']=='71febd' and op['cb8a']=='38bd23'
print(json.dumps(dict(status='VERIFIED_VM (fresh run + host assertions)',inputs={f:sha(f) for f in expected},fault_on=t(fault[0]),BD_on=t(bd[0]),fault_off=t(fault[1]),BD_off=t(bd[1]),on_delay=t(bd[0])-t(fault[0]),off_delay=t(bd[1])-t(fault[1]),gate_pass=sum(x['next']=='cb8d' for x in gates),gate_skip=sum(x['next']=='cbb0' for x in gates),update=t(updates[0]),frames=results,opcodes=op,log=log),indent=2))
