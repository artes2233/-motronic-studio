from pathlib import Path
import csv, json, re
d=Path(__file__).resolve().parent
root=d.parent.parent
roms={'b20':'stock25/b20/7951.bin','b25':'stock25/b25/7951.bin','cfaf':'temp_audit/7951.bin'}
def records(p):
 with p.open() as f:return list(csv.DictReader(f,delimiter=';'))
summary={}
mask=(root/'temp_audit/mask.bin').read_bytes()
def bytes_at(b,start,loc):return b[loc-start:]
assert bytes_at(mask,0x2000,0x2c5a).startswith(bytes.fromhex('b21e1d071ec67b1d'))
assert bytes_at(mask,0x2000,0x2c21).startswith(bytes.fromhex('b3017d801dc70196461d'))
for p in sorted((d/'evidence').iterdir()):
 rom=(root/roms[p.name[:-3]]).read_bytes()
 assert bytes_at(rom,0x8000,0x807d)[0]==0xfe
 assert bytes_at(rom,0x8000,0x8c10).startswith(bytes.fromhex('830164441c830162441e601e1cc09e1c'))
 assert bytes_at(rom,0x8000,0xc05c).startswith(bytes.fromhex('c09e1cc7010d4027'))
 contexts=records(p/'context.csv'); replies=records(p/'snapshot_read.csv')
 sent=records(p/'wire.csv')
 assert all(r['wire_result']=='OK' and r['decoded']==r['sent'] for r in sent)
 b=bytes(int(r['decoded']) for r in sent)
 assert len(replies)==28 and len(contexts)==84
 nums=[int(r['seq'],16) for r in replies]
 assert nums==list(range(3,58,2))
 matches=0; reads=[]
 for i,r in enumerate(replies):
  r1,r2,r3=contexts[i*3:i*3+3]
  assert [x['kind'] for x in (r1,r2,r3)]==['read9d','read9e','reply']
  assert int(r1['cycle'])<int(r2['cycle'])<int(r3['cycle'])==int(r['response_cycle'])
  data=bytes(int(n,16) for n in r['data_hex'].split())
  assert data==bytes((int(r1['r09d']),int(r2['r09e'])))==b'\x00\xf8'
  assert bytes((5,nums[i],0xfe,0,0xf8,3)) in b
  adc=int(r1['adc0']);addr=0x6bfc+2*(adc>>2);lut=int.from_bytes(rom[addr:addr+2],'little')
  v=int(r1['v457c']);matches+=lut==v
  reads.append(dict(adc=adc,lut=lut,v457c=v,maf_div4=v/4,maf_div8=v/8,maf_x02=v*.2))
 s=(p/'summary.txt').read_text()
 assert re.search('status=client_done steps=(\\d+)',s) and 'software_resets=0' in s and 'ROM_check=PASS' in s
 prod=records(p/'producer.csv')
 assert {r['pc'] for r in prod if r['d9_old']!=r['d9_new']}=={'3a4c','3a62','3a7c','3ae2'}
 assert {r['pc'] for r in prod if r['dE_old']!=r['dE_new']}=={'3a4c','3a62','3a7c','3ae2','8c1d','c05c'}
 assert all(int(r['r1c'],16)&255==int(r['dE_new'],16) for r in prod if r['pc'] in ('8c1d','c05c'))
 metrics=('adc0','adc6','v457c','v44cc','v4472','cd','v4640','v44ce','v44d0')
 summary[p.name]=dict(steps=int(re.search('steps=(\\d+)',s)[1]),fe_replies=len(replies),matches_adc0_current_lut=matches,
  metric_values={k:sorted({int(r[k]) for r in contexts if r['kind']=='read9d'}) for k in metrics},
  illustrative_not_physical_ranges={k:[min(r[k] for r in reads),max(r[k] for r in reads)] for k in ('maf_div4','maf_div8','maf_x02')})
assert len(summary)==6
def count(key):return sum(r[key] for r in summary.values())
(d/'report.json').write_text(json.dumps(dict(total_fe_replies=count('fe_replies'),total_instructions=count('steps'),results=summary),indent=2)+'\n')
print(count('fe_replies'),count('steps'),count('matches_adc0_current_lut'))
for k,r in summary.items():
 print(k,r['metric_values']['v457c'],r['metric_values']['v44cc'],r['metric_values']['v4472'],r['metric_values']['cd'],r['matches_adc0_current_lut'])
