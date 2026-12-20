from pathlib import Path
import csv,json,hashlib
from collections import Counter
p=Path(__file__).resolve().parent;root=p.parent.parent;result={}
for name in ('b20','b25','cfaf'):
 b=(root/('temp_audit/7951.bin' if name=='cfaf' else f'stock25/{name}/7951.bin')).read_bytes()
 word=lambda addr:int.from_bytes(b[addr-0x8000:addr-0x8000+2],'little')
 low,high=word(0xebb6),word(0xebb4)
 lut=[word(0xebfc+2*i) for i in range(256)]
 assert low<=high and lut==sorted(lut)
 case=list(csv.DictReader((p/f'{name}.csv').open()));modes={}
 for mode in (0,1):
  full=[r for r in case if r['kind']=='full' and int(r['ioc2_fast'])==mode]
  phase=[r for r in case if r['kind']=='sample_phase' and int(r['ioc2_fast'])==mode]
  assert [int(r['adc0_expected']) for r in full]==list(range(1024)) and len(phase)==70
  for r in full+phase:
   assert int(r['ok'])==1 and int(r['adc0_latch'])>>2==int(r['idx'])
   assert lut[int(r['idx'])]==int(r['raw_observed'])
   assert int(r['adc6_latch'])>>2==int(r['byte4640_observed'])
  modes['fast' if mode else 'slow']={'static_codes':len(full),'post_latch_steps':len(phase),'wait_cycles':dict(Counter(int(r['wait_cycles']) for r in full+phase))}
 vals=lambda pred:[i for i,z in enumerate(lut) if pred(z)]
 result[name]={'cases':len(case),'instruction_steps':sum(int(r['steps']) for r in case),'rom_sha256':hashlib.sha256(b).hexdigest(),'table_endpoints':[lut[0],lut[-1]],'distinct_outputs':len(set(lut)),'threshold_words':[low,high],'below_idx':vals(lambda z:z<low),'above_idx':vals(lambda z:z>high),'modes':modes}
print(json.dumps(result,indent=2))
(p/'report.json').write_text(json.dumps(result,indent=2)+'\n')
