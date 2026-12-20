from pathlib import Path as P
import csv,json,hashlib,re
from host_sync import Decoder,valid
names=['base','mirror4','stationary180k','strict_base']
addresses=[0x4472,0x4473,0x457c,0x457d,0x44cc,0x44cd,0x44d8,0x44d9,0x4802,0xd2,0xcb,0xd4,0xd0,0xd5,0xc8,0xd9,0x44ea,0x44eb,0x4006,0xc2,0x4801]
result={}
for name,expected_lost in zip(names,[16,0,0,17]):
 p=P(name);raw=(p/'uart.bin').read_bytes(); frames=[raw[i:i+24] for i in range(0,len(raw)-23,24)];rows=list(csv.DictReader((p/'field_reads.csv').open(),delimiter=';'));init=list(csv.DictReader((p/'startup.csv').open(),delimiter=';'));summary=(p/'summary.txt').read_text();diag=list(csv.DictReader((p/'diagnostics.csv').open(),delimiter=';'))
 assert f'HSI_lost={expected_lost} ' in summary and 'software_resets=0' in summary and 'wd=0 ' in summary and 'ROM_check=CODE_FAI' in summary
 assert len([r for r in diag if r['event']=='lost'])==expected_lost
 assert len(frames)==310 and len(rows)>=21*len(frames)
 for i,f in enumerate(frames):
  r=rows[i*21:(i+1)*21];assert valid(f) and f[2:23]==bytes(int(x['raw'],16) for x in r) and [int(x['address'],16) for x in r]==addresses
 d=Decoder();out=[]
 for i in range(0,len(raw),37):out+=d.feed(raw[i:i+37])
 assert out==frames[:-1]
 def first(pc):return next((r for r in init if r['pc']==pc),None)
 copy=first('fa0f');end=first('fa19');exit=first('fa39');assert exit
 assert bool(copy)==(name!='mirror4')
 if copy:
  assert len([r for r in init if r['pc']=='fa0f'])==1998
  assert not int(copy['psw'],16)&0x200 and int(copy['mask1'],16)==0
  assert int(end['cycle'])-int(copy['cycle'])==107884
  assert exit['rw6c']=='51fc' and exit['ram4801']=='1'
 else:assert exit['rw6c']=='ebfa' and exit['ram4801']=='0'
 m=(p/'memory.bin').read_bytes()
 result[name]={'lost':expected_lost,'frames':len(frames),'verified_fields':21*len(frames),'partial_field_reads':len(rows)-21*len(frames),'trailing_bytes':len(raw)%24,'unique_frames':len(set(frames)),'copy_entry':copy,'copy_exit':end,'startup_exit':exit,'final_rw6c':hex(int.from_bytes(m[0x6c:0x6e],'little')),'final_4801':m[0x4801],'summary':summary,'input_hash':hashlib.sha256(P('base.csv' if name=='strict_base' else name+'.csv').read_bytes()).hexdigest()}
print(json.dumps(result,indent=2));P('verify.json').write_text(json.dumps(result,indent=2)+'\n')
