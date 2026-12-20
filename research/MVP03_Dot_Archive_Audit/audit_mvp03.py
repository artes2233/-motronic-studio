import zipfile,json,csv,collections,hashlib,pathlib
P=pathlib.Path(__file__).resolve().parent
def h(b): return hashlib.sha256(b).hexdigest()
report={'scope':'Independent host review of saved native observer evidence; not a new VM execution, physical measurement or full MVP acceptance.','archives':{}}
for p in sorted(P.glob('*.zip')):
 with zipfile.ZipFile(p) as z:
  assert z.testzip() is None
  pairs=[x.split(maxsplit=1) for x in z.read('SHA256SUMS').decode().splitlines() if x.strip()]
  for digest,n in pairs: assert h(z.read(n.lstrip('* ').removeprefix('./')))==digest
  report['archives'][p.name]={'sha256':h(p.read_bytes()),'size':p.stat().st_size,'member_hashes_verified':len(pairs),'crc':'PASS'}
with zipfile.ZipFile(P/'Motronic_P02_MVP_ADC03_NativeObserver.zip') as z:
 events={};counts=collections.Counter()
 for name in ['observed/adc_lifecycle.csv','observed/adc_ram_access.csv','observed/adc_result_reads.csv']:
  for r in csv.DictReader(z.read(name).decode().splitlines(),delimiter=';'):
   seq=int(r['seq']);assert seq not in events;events[seq]=r;counts[r['kind']]+=1
 assert set(events)==set(range(1,len(events)+1))
 receipts=[]
 for r in csv.DictReader(z.read('transition_receipts.csv').decode().splitlines()):
  e={}
  for prefix,pc,kind in [('apply','dae1','A'),('sample','da4e','S'),('complete','dab8','C'),('result_read','dabb','R'),('lut_write','e0ae','w'),('effective_write','e0c1','w'),('lut_read','c35e','r'),('effective_read','e271','r')]:
   val=events[int(r[prefix+'_seq'])];assert val['cycle']==r[prefix+'_tick'] and val['pc']==pc and val['kind']==kind;e[prefix]=val
  assert e['sample']['value']==r['adc0_raw10']
  for prefix,field in [('lut_write','lut_raw'),('effective_write','effective_raw')]:
   val=e[prefix]; second=events[int(val['seq'])+1];assert second['pc']==val['pc'] and second['cycle']==val['cycle'] and second['kind']=='w' and int(second['address_hex'],16)==int(val['address_hex'],16)+1
   assert int(val['value'])+256*int(second['value'])==int(r[field])
  receipts.append(e)
 report['adc']={'event_count':len(events),'counts':dict(counts),'contiguous_sequence':True,'receipts':receipts,'unique_sample_to_filter_lineage':'not proven'}
with zipfile.ZipFile(P/'Motronic_MVP_CPU02B_Native_Operand_Witness.zip') as c,zipfile.ZipFile(P/'Motronic_MVP_ALG02B_4490_Witness.zip') as a:
 cr={(r['run'],int(r['store44d8_tick'])):r for r in csv.DictReader(c.read('results/chains.csv').decode().splitlines())}
 ar=json.loads(a.read('report.json')); rows=[]
 for run,r in ar['runs'].items():
  for w in r['witnesses']:
   row=cr[(run,w['store_tick'])]
   for k,l in [('state_4490','ram4490_read'),('r42_before','r42_before_correction'),('r42_after','r42_after_correction'),('coefficient_44e2','factor44e2'),('word_44d8','raw44d8')]: assert int(row[l])==w[k]
   assert w['r42_after']*w['coefficient_44e2']//32768==w['word_44d8']
   rows.append({'run':run,**w})
 report['cross_witness']={'matches':len(rows),'cpu_chain_count':len(cr),'same_input_scenarios_not_independent_treatments':True,'rows':rows}
report['P06_bridge']='CRC and all manifest hashes verified; 1499 source joins not independently executed.'
report['result']='PASS for stated scope'
(P/'MVP03_Dot_Archive_Audit.json').write_text(json.dumps(report,indent=2)+'\n')
print(len(report['archives']),sum(i['member_hashes_verified'] for i in report['archives'].values()),report['adc']['event_count'],report['cross_witness']['matches'])
