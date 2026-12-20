from pathlib import Path
from csv import DictReader
from collections import Counter
import json,re
p=Path('.')
def rows(f):
 with f.open() as inp:return list(DictReader(inp,delimiter=';'))
def stable(x,a,b,t='cycle'):return [r for r in x if a<=int(r[t])<b]
spans={'locked':(30000000,40000000),'hold':(46000000,74000000),'regained':(78000000,115000000)}
report={}; counts=Counter()
for n,rom in {'b20':'../stock25/b20/7951.bin','b25':'../stock25/b25/7951.bin','cfaf':'../temp_audit/7951.bin'}.items():
 b=Path(rom).read_bytes();masks=b[0x166:0x186]
 assert masks.hex()=='fefdfbf7efdffffff6eddbf6eddbffff01020408102000000912240912240000'
 report[n]={}; stable_data={}
 for mode in ('good','loss','early'):
  d=p/f'v2-{mode}-{n}'; rr=rows(d/'phase.csv')
  sb=(d/'summary.txt').read_text()
  assert all(x in sb for x in ('status=limit steps=9000000','wd=0','HSI_lost=0','HSI_late=0','HSO_overwrite=0','software_resets=0','ROM_check=PASS')),sb
  ref=p/f'ref-{mode}-{n}'
  if ref.is_dir():
   for f in ref.iterdir(): assert f.read_bytes()==(d/f.name).read_bytes(),f
   counts['same_nonobserver_files']+=len(list(ref.iterdir()))
  def by(pc):return [r for r in rr if r['pc']==pc]
  def summary(r):return {k:int(r[k]) for k in ('cycle','a8','a9','d6','400e','46c7','4576','dtc54','a8_after','400e_after','46c7_after')}
  hw=rows(d/'phase_bus.csv')
  b41=[r for r in hw if r['pc']=='ddeb' and r['address']=='6041']
  for a,z in zip(by('ddeb'),b41,strict=True):assert int(a['ra6'])==int(z['value'],16)
  counts['6041_bus_verified']+=len(b41)
  for pc in ('e3fc','e401'):
   al=[r for r in hw if r['pc']==pc and r['address']=='6040']
   for a,z in zip(by(pc),al,strict=True): assert int(z['value'],16)==int(a['r38'])
   counts['6040_command_bus_verified']+=len(al)
  failures=by('9263'); clear=by('9266'); rec=by('927a')
  assert len(failures)==len(clear)==len(rec)==(mode!='good')
  fcheck=[r for r in by('9297') if (int(r['400e'])^int(r['400e_after']))&2]
  assert len(fcheck)==2*(mode!='good')
  for a,z,y in zip(failures,clear,rec,strict=True):
   assert a['next']=='a72f' and y['next']=='a79e' and int(a['a9']) not in (0x55,0xaa) and int(y['a9']) in (0x55,0xaa)
   assert int(a['d6'])>100 and int(a['46c7'])<int(a['4576'])
   assert int(z['a8'])&0x40 and not int(z['a8_after'])&0x40
   assert int(y['a8'])&0x40 and int(y['400e'])&2
   assert int(fcheck[0]['400e_after'])&2 and not int(fcheck[1]['400e_after'])&2
   if mode=='early':
    assert int(a['d6'])==101
    assert any(int(q['cycle'])>6000000 and int(q['d6'])==100 and q['next']=='9285' for q in by('9230'))
  fr=[r for r in rows(d/'exchange.csv') if r['length']=='5']
  sd={}
  for name,(t0,t1) in spans.items():
   ispair=(name=='hold' and mode!='good')
   expected_idx=set(range(8,14) if ispair else range(6))
   outs=stable(by('ddeb'),t0,t1);picks=Counter()
   for q in outs:
    idx=int(q['r97']); value=int(q['ra6'])
    assert bool(int(q['a8'])&64)==(not ispair)
    assert idx in expected_idx or idx-16 in expected_idx
    assert value==(masks[idx] if idx<16 else 255)
    picks[idx]+=1
   assert set(picks)==expected_idx|{i+16 for i in expected_idx}
   frames=stable(fr,t0,t1,'ack_cycle')
   cmd=[int(a['command_hex'],16) for a in frames]
   assert set(cmd)==set(range(0x10,0x16)) and all((b+6-a)%6==1 for a,b in zip(cmd,cmd[1:]))
   sd[name]=[(a['data_hex'],a['command_hex'],a['word_le_raw']) for a in frames]
   report[n].setdefault(mode,{}).setdefault('windows',{})[name]=dict(mask_writes=len(outs),r97=dict(picks),frames=len(frames),word=sorted(set(q['word_le_raw'] for q in frames)))
   counts['stable_mask_checks']+=len(outs)
   counts['stable_native_board_frames']+=len(frames)
  stable_data[mode]=sd
  report[n][mode].update(fail=[summary(r) for r in failures],clear=[summary(r) for r in clear],recover=[summary(r) for r in rec],flag_transitions=[summary(r) for r in fcheck],summary=sb.splitlines()[0])
 for mode in ('loss','early'):
  for name in spans:
   assert stable_data['good'][name]==stable_data[mode][name],(n,mode,name)
   counts['byte_equal_board_frames_vs_control']+=len(stable_data[mode][name])
report['totals']=dict(counts)
Path('result.json').write_text(json.dumps(report,indent=2)+'\n')
print(dict(counts))
