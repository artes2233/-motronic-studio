import pathlib,tempfile,shutil,json
from full_journal import ROOT,load
cases=[
 ('dropped_row','adc_ram_access.csv',lambda b:b[:b.rfind(b'\n',0,len(b)-1)+1]),
 ('duplicate_row','adc_ram_access.csv',lambda b:b+b.splitlines(keepends=True)[-1]),
 ('wrong_hash_manifest','exact_source_manifest.json',lambda b:b.replace(b'6706fde5',b'00000000',1)),
 ('wrong_kind','adc_result_reads.csv',lambda b:b.replace(b';R;',b';r;',1)),
 ('wrong_seq','adc_ram_access.csv',lambda b:b.replace(b'10;',b'99;',1)),
 ('mixed_run','transition_receipts.csv',lambda b:b.replace(b'MVP-ADC-ABA-observer01',b'MVP-ADC-OTHER-observer02',1)),
 ('damaged_pair','adc_ram_access.csv',lambda b:b.replace(b'49024;12049794;e0ae;w;457d;2;0',b'49024;12049794;e0ae;w;457d;3;0',1)),
]
src_names=['adc_lifecycle.csv','adc_ram_access.csv','adc_result_reads.csv','report.json','transition_receipts.csv','source_pins.json','exact_source_manifest.json']
results=[]
for label,name,mutate in cases:
 with tempfile.TemporaryDirectory() as td:
  p=pathlib.Path(td)
  for n in src_names:shutil.copyfile(ROOT/n,p/n)
  orig=(p/name).read_bytes();changed=mutate(orig)
  assert changed!=orig,label
  (p/name).write_bytes(changed)
  try:load(p);raise AssertionError('unexpected ACCEPT: '+label)
  except ValueError as e:results.append({'case':label,'status':'REJECTED','reason':str(e)})
print(json.dumps(results,indent=2))
