"""Independent full archived ADC03 lossless journal exporter. Standard library, read-only inputs."""
import collections,csv,gzip,hashlib,json,pathlib,re,sys,tempfile
ROOT=pathlib.Path(__file__).resolve().parent
MANIFEST_SHA='73c4f04d0f695bbc847e55b26a0a04e7ac2f5ee4fb201502782d4d1fe016c36e'
FILES={'adc_lifecycle.csv':('observed/adc_lifecycle.csv',set('ZASBC')),'adc_ram_access.csv':('observed/adc_ram_access.csv',set('wr')),'adc_result_reads.csv':('observed/adc_result_reads.csv',{'R'})}
STAGES={'Z':'OBSERVER_MARKER','A':'INPUT_APPLIED','S':'ADC_SAMPLE','B':'ADC_BUSY','C':'ADC_COMPLETE','R':'ADC_REGISTER_READ','w':'RAM_BYTE_WRITE','r':'RAM_BYTE_READ'}
FIELDS=['seq','cycle','pc','kind','address_hex','value','aux']
ROLES={'apply':('A','dae1','0'),'sample':('S','da4e','8'),'complete':('C','dab8','2'),'result_read':('R','dabb','3'),'lut_write':('w','e0ae','457c'),'effective_write':('w','e0c1','8c'),'lut_read':('r','c35e','457c'),'effective_read':('r','e271','8c')}
def sha(b):return hashlib.sha256(b).hexdigest()
def fail(msg):raise ValueError(msg)
def load(root):
 root=pathlib.Path(root)
 mb=(root/'exact_source_manifest.json').read_bytes()
 if sha(mb)!=MANIFEST_SHA:fail('MANIFEST_SHA')
 m=json.loads(mb)
 raw={}
 for member,meta in m['files'].items():
  name=member.rsplit('/',1)[-1];b=(root/name).read_bytes()
  if len(b)!=meta['bytes'] or sha(b)!=meta['sha256']:fail('MEMBER_SHA:'+name)
  raw[member]=b
 report=json.loads(raw['report.json'])
 receipts=list(csv.DictReader(raw['transition_receipts.csv'].decode().splitlines()))
 if len(receipts)!=2:fail('RECEIPT_COUNT')
 def pin(key,reportkey):
  v={r[key] for r in receipts}
  if len(v)!=1 or next(iter(v))!=report[reportkey]:fail('PIN:'+key)
  return next(iter(v))
 ident={'run_id':pin('run_id','run_id'),'rom_sha256':pin('rom_sha','rom_sha'),'mask_sha256':pin('mask_sha','mask_sha'),'source_archive_sha256':pin('source_archive_sha','source_archive_sha'),'observer_archive_sha256':m['archive_sha256'],'scenario_sha256':None,'scenario_sha_status':'NOT_IN_RECEIPT','source_manifest_sha256':MANIFEST_SHA,'schema_version':'motronic_studio_adc03_full.v1','time_basis':'MODEL_CYCLES','causal_basis':'UNKNOWN'}
 n=report['events']
 if n!=146739:fail('ARCHIVE_EVENT_COUNT')
 data,counts,pairs,adjacent_only=project_raw(raw,ident,n,report['counts'],report['word_witnesses'])
 out_receipts=[]
 for rr in receipts:
  for role,(kind,pc,addr) in ROLES.items():
   ev=data[int(rr[role+'_seq'])]
   if (ev['native_kind'],ev['pc_hex'],ev['address_hex'],ev['cycles'])!=(kind,pc,addr,int(rr[role+'_tick'])):fail('RECEIPT_ROLE:'+role)
   if role in ('apply','sample') and ev['value_raw']!=int(rr['adc0_raw10']):fail('RECEIPT_INPUT')
   if role=='result_read' and ev['value_raw']!=int(rr['result_high_byte']):fail('RECEIPT_ADC')
   if role=='complete' and ev['value_raw']!=int(rr['adc0_raw10'])*64:fail('RECEIPT_COMPLETE')
   if role.startswith(('lut_','effective_')) and ev.get('word_le_u16')!=int(rr['lut_raw' if role.startswith('lut_') else 'effective_raw']):fail('RECEIPT_WORD')
  out_receipts.append({'target_tick':int(rr['target_tick']),'lut_raw':int(rr['lut_raw']),'effective_raw':int(rr['effective_raw']),'lineage':rr['lineage']})
 return data,{'events':n,'counts':dict(counts),'same_pc_cycle_pairs':pairs,'adjacent_only_pairs':adjacent_only,'verified_receipt_events':16,'receipts':out_receipts,**ident}
def project_raw(raw,ident,n,expected_counts,expected_pairs=None):
 data={}
 for name,(member,kinds) in FILES.items():
  member_sha=sha(raw[member])
  reader=csv.DictReader(raw[member].decode().splitlines(),delimiter=';')
  if reader.fieldnames!=FIELDS:fail('FIELDS:'+name)
  for lineno,r in enumerate(reader,2):
   if r['kind'] not in kinds or not re.fullmatch('[0-9a-f]+',r['pc']) or not re.fullmatch('[0-9a-f]+',r['address_hex']):fail('FORMAT')
   i=int(r['seq']);c=int(r['cycle']);v=int(r['value'])
   if i in data or i<=0 or c<0 or v<0:fail('SEQ_OR_RANGE')
   if r['kind'] in 'wr' and v>255:fail('RAM_BYTE_RANGE')
   data[i]={**ident,'seq':i,'cycles':c,'native_kind':r['kind'],'stage':STAGES[r['kind']],'pc_hex':r['pc'],'address_hex':r['address_hex'],'value_raw':v,'aux_raw':r['aux'],'raw':r,'source_member':member,'source_member_sha256':member_sha,'source_line':lineno,'pair_status':'UNPAIRED','pair_atomicity':'UNKNOWN'}
 if set(data)!=set(range(1,n+1)):fail('SEQ_GAP_OR_COUNT')
 counts=collections.Counter(data[i]['native_kind'] for i in range(1,n+1))
 if dict(counts)!=expected_counts:fail('COUNTS')
 if any(data[i]['cycles']>data[i+1]['cycles'] for i in range(1,n)):fail('CYCLE')
 used=set();pairs=0;adjacent_only=0
 for i in range(1,n):
  a,b=data[i],data[i+1]
  if i in used or a['native_kind'] not in 'wr' or a['native_kind']!=b['native_kind']:continue
  if int(b['address_hex'],16)!=int(a['address_hex'],16)+1:continue
  same=a['pc_hex']==b['pc_hex'] and a['cycles']==b['cycles']
  w=a['value_raw']+256*b['value_raw'] if same else None
  if same:pairs+=1
  else:adjacent_only+=1
  for x,y,role in ((a,b,'LOW'),(b,a,'HIGH')):
   x.update(pair_status='SAME_PC_CYCLE_BYTE_PAIR' if same else 'ADJACENT_ONLY_NOT_WORD',partner_seq=y['seq'],pair_role=role,raw_bytes_le=[a['value_raw'],b['value_raw']],word_le_u16=w)
  used.update([i,i+1])
 if expected_pairs is not None and pairs!=expected_pairs:fail('PAIR_COUNT')
 return data,counts,pairs,adjacent_only
def emit(data,summary,outpath=None):
 h=hashlib.sha256()
 f=pathlib.Path(outpath).open('xb') if outpath else None
 gz=gzip.GzipFile(filename='',mode='wb',fileobj=f,mtime=0) if f else None
 try:
  for i in range(1,len(data)+1):
   row=(json.dumps(data[i],sort_keys=True,separators=(',',':'))+'\n').encode()
   h.update(row)
   if gz:gz.write(row)
 finally:
  if gz:gz.close()
  if f:f.close()
 return {**summary,'jsonl_sha256':h.hexdigest()}
if __name__=='__main__':
 d,s=load(ROOT);out=pathlib.Path(sys.argv[1]) if len(sys.argv)>1 else ROOT/'native_full_export.jsonl.gz'
 a=emit(d,s,out);b=emit(d,s)
 assert a==b
 with gzip.open(out,'rt') as f:
  for i,l in enumerate(f,1):
   assert json.loads(l)==d[i]
  assert i==len(d)
 a['roundtrip_events']=i;a['repeat_determinism']='PASS';a['gzip_sha256']=sha(out.read_bytes())
 (out.parent/'native_full_summary.json').write_text(json.dumps(a,indent=2)+'\n')
 print(json.dumps(a))
