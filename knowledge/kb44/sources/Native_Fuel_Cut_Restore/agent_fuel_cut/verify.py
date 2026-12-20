import csv,json,collections,struct
from pathlib import Path
p=Path(__file__).resolve().parent
root=p.parent
out={}
for mode in ('scenario','control','overlap'):
 for name in ('b20','b25','cfaf'):
  k=f'{mode}-{name}';d=p/'final'/k;ref=p/'ref'/k
  b=(root/('temp_audit/7951.bin' if name=='cfaf' else f'stock25/{name}/7951.bin')).read_bytes()
  lim=struct.unpack_from('<H',b,0x6a18)[0];assert lim==26000
  rr=[{k:int(v) if k not in ('pc','exec','next') else v for k,v in z.items()} for z in csv.DictReader((d/'cut.csv').open(),delimiter=';') if z['pc']==z['exec']]
  at=lambda x:[a for a in rr if a['pc']==x]
  s=(d/'summary.txt').read_text();assert all(x in s for x in ['status=limit steps=1000000','wd=0','HSI_lost=0','HSI_late=0','software_resets=0','ROM_check=PASS'])
  hits=0
  for aa,z in zip(at('e07f'),at('e08e'),strict=True):
   assert aa['r40']==aa['4472']
   high=bool(aa['bc']&2) or aa['r40']>lim
   assert z['c5']==(aa['c5']&0x9f)|(64 if high else 0)
   hits+=high
  main=[]
  for a,z in zip(at('e398'),at('e3b6'),strict=True):
   c5=a['c5']; modecut=bool(c5&0x47); prior=bool(a['b6']&8)
   assert z['r38']==((c5&0xb8)|a['r8e']|(0x40 if modecut else 0))
   assert z['b6']==((a['b6']&~8)|(8 if modecut else 0))
   assert z['r42']==(0 if modecut and not prior else a['r42'])
   main.append((z['cycle'],modecut,prior,c5,z['4472']))
  gate=0
  for a,z in zip(at('e518'),at('e594'),strict=True):
   if a['b6']&8:
    assert a['next']=='e591' and z['4648']==0 and a['4648']==0
    assert (a['44da'],a['44dc'])==(z['44da'],z['44dc'])
    gate+=1
   else:assert a['next']=='e51b'
  bus=list(csv.DictReader((d/'bus.csv').open(),delimiter=';'))
  cmd=at('e3fc');cmd2=at('e401')
  wbus=[x for x in bus if x['rw']=='W' and x['address_hex']=='6040' and x['pc_hex'] in ('e3fc','e401')]
  assert len(wbus)==len(cmd)*2==len(cmd2)*2
  for i,(a,z) in enumerate(zip(cmd,cmd2,strict=True)):
   v=a['r3a']&255
   assert v==z['r3a']&255
   assert bool(v&64)==bool(a['b6']&8)
   assert (wbus[2*i]['pc_hex'],wbus[2*i+1]['pc_hex'])==('e3fc','e401')
   assert int(wbus[2*i]['byte_hex'],16)==int(wbus[2*i+1]['byte_hex'],16)==v
  data=[x for x in csv.DictReader((d/'exchange.csv').open(),delimiter=';') if x['length']=='5']
  assert len(data)==len(cmd)
  for x,a in zip(data,cmd,strict=True):
   assert int(x['command_hex'],16)==(a['r3a']&255) and int(x['ack_cycle'])>a['cycle']
   assert int(x['word_le_raw'])==int(x['ram44d8'])
  w=[x for x in bus if x['rw']=='W' and x['pc_hex']=='df4a' and x['address_hex']=='6009']
  t=at('df4a')
  assert len(w)==len(t)
  for x,a in zip(w,t,strict=True):
   assert not(a['b6']&8)
   assert a['4648']>0 and int(x['byte_hex'],16)==a['4648']-1
  rises=[v for v in main if v[1] and not v[2] and v[3]&64 and not v[3]&7]
  falls=[v for v in main if not v[1] and v[2] and v[0]>4000000]
  if mode=='scenario':
   assert len(rises)==len(falls)==1 and hits==165
   rise,fall=rises[0],falls[0]
   assert rise[-1]==26229 and fall[-1]==24615 and all(not(x['bc']&2) for x in at('e082'))
   start,stop=rise[0],fall[0]
   # Commands charge immediately and final frame is acknowledged shortly later.
   tt=[(a,x) for a,x in zip(cmd,data,strict=True) if start<a['cycle']<stop]
   assert len(tt)==165 and all(int(x['command_hex'],16)&64 for a,x in tt)
   assert int(tt[0][1]['word_le_raw'])==500 and any(int(x['word_le_raw'])!=500 for a,x in tt[1:])
   post=next(x for a,x in zip(cmd,data,strict=True) if a['cycle']>stop)
   assert not(int(post['command_hex'],16)&64)
   assert not [x for x in w if start<int(x['cycles'])<stop]
   postpulse=next(x for x in w if int(x['cycles'])>stop)
   extra=dict(rise=rise,restore=fall,cut_frames=len(tt),first_cut_frame=tt[0][1]['data_hex'],last_cut_frame=tt[-1][1]['data_hex'],first_restore_frame=post['data_hex'],first_restored_port6009=postpulse)
  elif mode=='control':
   assert not rises and not falls and hits==0
   extra={}
  else:
   assert len(rises)==1 and hits==165
   if name=='b20':
    assert not falls and any(v[0]>8439000 and v[1] and v[3]&2 and not v[3]&64 for v in main)
   else: assert len(falls)==1
   extra=dict(rise=rises[0],restore=falls)
  eq=0
  for f in ref.iterdir():
   assert (d/f.name).read_bytes()==f.read_bytes(),(k,f.name)
   eq+=1
  assert eq==21
  out[k]=dict(c5_threshold_cases=len(at('e07f')),c5_speed_true=hits,command_modes=len(main),cut_accumulator_gate=gate,frame_count=len(data),writes_6009=len(w),baseline_equal=eq,**extra)
(p/'summary.json').write_text(json.dumps(out,indent=2)+'\n')
print(json.dumps(out,indent=2))
