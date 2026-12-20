#!/usr/bin/env python3
"""Verify saved virtual IAT/wake proof. No emulator, network, or device."""
from collections import Counter
import hashlib,json,pathlib,sys
p=pathlib.Path(__file__).resolve().parent
sha=lambda x:hashlib.sha256(x).hexdigest()
read=lambda f:json.loads(f.read_bytes())
e=p/'evidence'
eI=e/'iat';eR=e/'wake_virtual_release';eI2=e/'wake_virtual_idle';eB=e/'wake_baseline/trace_baseline'
qa=read(p/'acceptance/independent_qa.json')
assert qa['status']=='PASS_NARROW_IAT_AND_WAKE_READ_ONLY'
docs={'iat':read(eI/'receipt.json'),'release':read(eR/'receipt.json'),'idle':read(eI2/'receipt.json')}
actual={k:sha((f/'receipt.json').read_bytes()) for k,f in [('iat',eI),('release',eR),('idle',eI2)]}
assert actual==qa['receipts']
assert docs['iat']['status']=='PASS_NATIVE_IAT_ECT_SEPARATE_VIRTUAL_INPUTS'
assert docs['release']['status']=='FIRST_VIRTUAL_WAKE_GAP_PRESERVED'
assert docs['idle']['status']=='PASS_FIXED_TIME_INDEPENDENT_VIRTUAL_WAKE'
assert docs['release']['wrapper_sha256']==docs['idle']['wrapper_sha256']
assert not docs['idle']['active_runtime_pc_or_ram_gate']
assert docs['idle']['physical_ADS_K_L']=='UNPROVEN'
S=lambda f:read(f/'run.json')
out={}
for k,v in docs['iat']['runs'].items():
 d=eI/k;s=S(d);raw=d/'input_tape.csv'
 assert sha((d/'run.json').read_bytes())==v['capture_hash'] and sha(raw.read_bytes())==v['input_tape_hash']
 assert len(s['rows'])==16 and len(s['wire'])==180 and s['close_tick']==v['close_tick'] and s['status']=='PASS'
 for x in s['rows']:
  ref=x['joint_wire']; lo,hi=(ref['from_row']-2,ref['to_row']-2)
  rv=bytes(r[1] for r in s['wire'][hi-5:hi+1]); q=bytes(r[2] for r in s['wire'][lo:hi-5])
  assert rv==bytes.fromhex(x['response_hex']) and q==bytes.fromhex(x['request_hex'])
  assert x['seq']==rv[1]==q[1]+1 and rv[-1]==q[-1]==3
  assert x['raw']==int.from_bytes(rv[3:5],'big')==x['expected_raw']
  assert s['wire'][hi][0]==x['response_tick'] and s['wire'][lo][0]+s['wire'][lo][3]==x['request_tick']
  assert all(r[2]==(b^255) for r,b in zip(s['wire'][hi-5:hi],rv[:-1]))
 out[k]=s
assert out['A1']==out['A2']
def read_seq(case,seq):return next(z for z in out[case]['rows'] if z['seq']==seq)
assert read_seq('IAT_step',15)['raw']==620 and read_seq('A1',15)['raw']==read_seq('ECT_negative',15)['raw']==840
assert read_seq('IAT_step',19)['raw']==840 and read_seq('ECT_negative',13)['raw']==710 and read_seq('IAT_step',13)['raw']==852
base=read(eB/'result.json')
for sw, d in [('release',eR),('idle',eI2)]:
 for k,b in docs[sw]['runs'].items():
  x=b['result'];z=d/k
  assert x==read(z/'result.json') and sha((z/'wire.json').read_bytes())==x['wire_sha256'] and sha((z/'tape.csv').read_bytes())==x['tape_sha256']
  yes=sw=='idle' and k in ('clock_A1','clock_A2','clock_shifted')
  if yes:
   assert x['identity']==base['identity']==[19082456,'35303430303231363230'] and x['rows']==base['rows'] and x['close_tick']==base['close_tick']==20516098 and x['native_exit']==0
   assert x['wire_bytes']==len(read(z/'wire.json'))==30 and x['wire_sha256']==base['wire_sha256']
  else: assert not read(z/'wire.json') and not x['identity'] and not x['rows'] and x['close_tick'] is None
assert docs['idle']['runs']['clock_A1']['result']==docs['idle']['runs']['clock_A2']['result']
assert docs['idle']['runs']['clock_shifted']['result']['tape_sha256']!=docs['idle']['runs']['clock_A1']['result']['tape_sha256']
r1=eR/'clock_A1';r2=eI2/'clock_A1'
lines=lambda f:Counter((f/'tape.csv').read_text().splitlines())
d=lines(r1)-lines(r2)
assert sum(d.values())==1 and next(iter(d)).split(';')[-1]=='256' and not (lines(r2)-lines(r1))
def polls(z,prefix):
 return [tuple(map(int,s.split(',')[1:])) for s in (z/'native.txt').read_text().splitlines() if s.startswith(prefix+',')]
a=polls(r1,'POLL_PASSIVE');b=polls(r2,'POLL_PASSIVE');c=polls(eB,'POLL_BASELINE')
assert len(a)>200 and len(b)>200 and c[:200]==a[:200]==b[:200]
assert a[200]==(16116742,200,-1) and b[200]==(16116742,200,1)
print(json.dumps({'status':'PASS_SAVED_IAT_AND_FIXED_TIME_VIRTUAL_WAKE','fresh_native_capture_count_iat':4,
 'confirmed_iat_ect_responses':64,'fixed_time_native_start_read_close':3,'no_greeting_idle_wrong_and_release':True,
 'first_gap_cycle':16116742,'physical_sessions':0,'new_vm_runs_from_verifier':0}))
