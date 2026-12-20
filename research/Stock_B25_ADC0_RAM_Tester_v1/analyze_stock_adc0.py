#!/usr/bin/env python3
"""Read-only, receipt-pinned comparison of the existing bounded stock B25 VM runs."""
import argparse,bisect,csv,hashlib,io,json,re,stat,zipfile
from pathlib import Path
ROM='57302f5be00760fae50a1a4e033a19ba7206b0709201f44d5e21f086f4536822'
MASK='5923ed1baf97bf52dcd9b01f62e9414239412af846ad310ae63c539a473e61b8'
WORKER='ccdd7761bd94b1a430c5d22aa7ac3ba4156a0273ab73e37d56ba2d9ebcef8416'
BRIDGE='d7cf0dedc7c46b2bf832a9c3d00357f8b2d5370cc1987437fe080292f36d3539'
SIG='6e71e7a4154ab72cf68eef4f3656f1af86ea910577d30429198fc448f1c58462'
FIX='327421d06b7867fc29c21f5a593c032d868d7ef24f1a4241d4bec194c80f88c0'
LIFE='observed/adc_lifecycle.csv'; ADC='observed/adc_result_reads.csv'; RAM='observed/adc_ram_access.csv'; MAP='observed/maps.csv'
EVENT_HEADER=['seq','cycle','pc','kind','address_hex','value','aux']
MAP_HEADER=['cycle','kind','pc','axis_d2','axis_cd','axis_c9','descriptor_raw','table_ptr','result_q8_8','consumer_before_or_after']
ADDR=('008C','008D','457C','457D')
PC_ROLE={'DA4E':('S',{'0008','0000'}),'DA8D':('R',{'0002'}),'DAB8':('R',{'0002'}),'DABB':('R',{'0003'}),
 'E0AE':('w',{'457C','457D'}),'E0C1':('w',{'008C','008D'}),'C35E':('r',{'457C','457D'}),'E271':('r',{'008C','008D'})}
def need(v,e):
 if not v:raise ValueError(e)
def sha(b):return hashlib.sha256(b).hexdigest()
def rd(p,limit=16*1024*1024):
 p=Path(p);need(stat.S_ISREG(p.lstat().st_mode),'REGULAR_FILE_REQUIRED')
 with p.open('rb') as f:v=f.read(limit+1)
 need(len(v)<=limit,'FILE_LIMIT')
 return v
def num(s,cap=12_001_024):
 need(isinstance(s,str) and bool(re.fullmatch(r'0|[1-9][0-9]*',s)) and 0<=int(s)<=cap,'DECIMAL_RANGE')
 return int(s)
def hx(s):
 need(isinstance(s,str) and bool(re.fullmatch(r'[0-9a-fA-F]{1,4}',s)),'HEX16')
 return s.upper().zfill(4)
def unique(items):
 out={}
 for k,v in items:
  need(k not in out,'DUPLICATE_JSON_KEY');out[k]=v
 return out
def decode(v):return json.loads(v.decode('utf-8'),object_pairs_hook=unique,parse_constant=lambda _:need(False,'NONFINITE_JSON'))
def writej(p,v):p.write_text(json.dumps(v,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
def lines(data,header):
 r=csv.DictReader(io.StringIO(data.decode('ascii'),newline=''),delimiter=';',strict=True)
 need(r.fieldnames==header,'CSV_HEADER')
 for i,x in enumerate(r,2):
  need(set(x)==set(header) and all(v is not None for v in x.values()),'CSV_COLUMNS')
  yield i,x
def parse_events(data,member):
 prev=(0,0)
 for line,x in lines(data,EVENT_HEADER):
  e={'member':member,'source_line':line,'seq':num(x['seq'],100000),'tick':num(x['cycle']),'pc':hx(x['pc']),
   'kind':x['kind'],'address':hx(x['address_hex']),'value':num(x['value'],65535),'aux':int(x['aux'])}
  if member==RAM:need(e['kind'] in ('w','r') and e['address'] in ADDR and e['value']<=255,'RAM_SCOPE')
  need((e['tick'],e['seq'])>prev,'EVENT_ORDER');prev=e['tick'],e['seq'];yield e
def mt(data):
 for n,x in lines(data,MAP_HEADER):
  yield {'member':MAP,'source_line':n,'tick':num(x['cycle']),'kind':x['kind'],'pc':hx(x['pc']),'table':hx(x['table_ptr']),
   'D2_RAW':num(x['axis_d2'],255),'CD_RAW':num(x['axis_cd'],255),'C9_RAW':num(x['axis_c9'],255),
   'result_raw_q8_8':num(x['result_q8_8'],65535),'consumer_raw_snapshot':num(x['consumer_before_or_after'],65535),
   'linkage':'NEARBY_MODEL_MAP_OBSERVATION_ONLY_NO_OPERAND_LINEAGE'}
def attachment(path,pin):
 raw=rd(path,32768);need(sha(raw)==pin,'EVIDENCE_ATTACHMENT_PIN');return decode(raw)
def label(ev,profile,index):
 if profile.get('rom_sha256')!=ROM or profile.get('mask_sha256')!=MASK:return None
 k=ev['pc'];tpl=PC_ROLE.get(k)
 if not tpl or ev['kind']!=tpl[0] or ev['address'] not in tpl[1]:return None
 v=index['entries'][k]
 return {'label_ru':v['label_ru'],'role':v['role'],'evidence_level':v['evidence_level'],'refs':v['refs']}
def evref(e):
 return {k:e[k] for k in ('seq','tick','pc','kind','address','value','member','source_line')}
def locus(e):
 r=evref(e);r['observation_width_bits']=8 if e['kind'] in ('w','r','R') else None
 r['machine_operation_width']='NOT_RECORDED';r['atomicity']='UNKNOWN';return r
def bundle(d):
 path=d/'capture.zip';rp=d/'launcher_receipt.json';b=rd(path);r=rd(rp,8192)
 x=decode(r);need(x['schema']=='motronic405-fresh-receipt.v1' and sha(b)==x['export_sha256'],'DETACHED_CAPTURE_SHA')
 with zipfile.ZipFile(io.BytesIO(b)) as z:
  meta=z.infolist();names=z.namelist()
  need(len(meta)==len(set(names))==18 and all(0<=p.file_size<=8*1024*1024 for p in meta) and sum(p.file_size for p in meta)<32*1024*1024,'ZIP_BOUNDS')
  mb=z.read('manifest.json');m=decode(mb)
  need(sha(mb)==x['manifest_sha256'] and all(m[k]==x[k] for k in ('run_id','job_id','launcher_nonce')),'DETACHED_MANIFEST_IDENTITY')
  need(m.get('rom_sha256')==ROM and m.get('mask_sha256')==MASK and m.get('worker_sha256')==WORKER,'WRONG_PROFILE_REJECTED_BEFORE_LABELS')
  need(m['schema']=='motronic405-fresh-manifest.v1' and m['time_basis']=='MODEL_CYCLES' and m['source_mode']=='FRESH_STOCK_B25_VM' and
       m['transport']=='NONE' and m['physical_measurement'] is False,'MODEL_ONLY_CAPTURE')
  files={n:z.read(n) for n in names if n!='manifest.json'}
  need(set(files)==set(m['files']),'MEMBER_SET')
  for k,v in files.items():need(m['files'][k]=={'bytes':len(v),'sha256':sha(v)},'MEMBER_SHA')
 return {'run_id':m['run_id'],'capture_sha256':sha(b),'receipt_sha256':sha(r),'profile':m,'files':files,
         'scenario':decode(files['scenario.json']),'events':{n:list(parse_events(files[n],n)) for n in (LIFE,ADC,RAM)},'map':list(mt(files[MAP]))}
def event_profile(d):
 return {k:d['profile'][k] for k in ('rom_sha256','mask_sha256')}
def scope_events(c):
 return {n:[(e['seq'],e['tick'],e['pc'],e['kind'],e['address'],e['value'],e['aux']) for e in c['events'][n]] for n in (LIFE,ADC,RAM)}
def native_roles(c):
 return {k:sha(v) for k,v in c['files'].items() if k.startswith('observed/') or k in ('scenario.json','input_tape.csv')}
def adc_apply(c):
 return [e for e in c['events'][LIFE] if e['kind']=='A' and e['address']=='0000']
def adc_window(c,B):
 ll=c['events'][LIFE];sample=next(e for e in ll if e['tick']>=B and e['kind']=='S' and int(e['address'],16)&7==0)
 completion=next(e for e in ll if e['kind'] in ('S','C') and e['seq']>sample['seq'])
 need(completion['kind']=='C' and completion['value']==(sample['value']<<6),'ADC_RESULT_RELATION')
 following=next((e['seq'] for e in ll if e['kind']=='S' and e['seq']>completion['seq']),100001)
 rs=[e for e in c['events'][ADC] if e['kind']=='R' and completion['seq']<e['seq']<following]
 low=next((e for e in rs if e['address']=='0002' and e['pc']=='DAB8'),None)
 high=next(e for e in rs if e['address']=='0003' and e['pc']=='DABB')
 need(high['value']==completion['value']>>8,'ADC_HIGH_EXACT')
 if low:need(low['value']==completion['value']&255 and low['seq']<high['seq'],'ADC_LOW_EXACT')
 return {'sample':evref(sample),'completion_model_event':evref(completion),'low_read_byte':locus(low) if low else None,'high_read_byte':locus(high)}
def tape(c):
 b=c['files']['input_tape.csv'].decode().splitlines()
 p=[tuple(x.split(';')) for x in b]
 need(bool(p) and all(len(x)==4 for x in p) and p[0][0]=='0' and p[0][1]=='BOARD','TAPE_FORMAT')
 return p
def chronological_ram(c,index):
 last={};count={'r':0,'w':0,'reads_prior_write_exact':0,'reads_prior_not_seen':0};res=[]
 for p in c['events'][RAM]:
  k=p['kind'];count[k]+=1
  q=last.get(p['address']);row={**locus(p),'label':label(p,event_profile(c),index),'previous_observed_write':None,'same_value_after_last_observed_write':None}
  if k=='w':last[p['address']]=p
  elif q:
   need(q['seq']<p['seq'] and q['value']==p['value'],'RAM_READ_AFTER_WRITE')
   row['previous_observed_write']=evref(q);row['same_value_after_last_observed_write']=True;count['reads_prior_write_exact']+=1
  else:count['reads_prior_not_seen']+=1
  res.append(row)
 return res,count
def asof(rows,t,address):
 a=[x for x in rows if x['kind']=='w' and x['address']==address]
 ticks=[x['tick'] for x in a];j=bisect.bisect_right(ticks,t)-1
 return (a[j],t-ticks[j]) if j>=0 else (None,None)
def next_event(rows,t,address,kind,pc=None):
 return next((x for x in rows if x['kind']==kind and x['address']==address and x['tick']>=t and (not pc or pc==x['pc'])),None)
def short_pair(rows,base):
 if not base:return {'source':None}
 write=base;rd=next((r for r in rows if r['kind']=='r' and r['address']==write['address'] and
   r['previous_observed_write'] and r['previous_observed_write']['seq']==write['seq']),None)
 rfirst=next((r for r in rows if r['kind']=='r' and r['address']==write['address'] and
   r['pc']=='C35E' and r['previous_observed_write'] and r['previous_observed_write']['seq']==write['seq']),None)
 return {'write':write,'first_read_of_observed_byte':rd,'consumer_C35E_read_of_observed_byte':rfirst,
         'map_operand_read_link':'NOT_DEMONSTRATED'}
def csv_out(p,rows):
 need(len(rows)>0,'EMPTY_REPORT_CSV')
 with p.open('w',newline='',encoding='utf-8-sig') as f:
  c=csv.DictWriter(f,fieldnames=list(rows[0]));c.writeheader();c.writerows(rows)
def flat_events(name,rows):
 for r in rows:
  ann=r['label'];w=r['previous_observed_write']
  yield {'lane':name,'tick':r['tick'],'seq':r['seq'],'event':r['kind'],'pc':r['pc'],'address':r['address'],'raw_byte':r['value'],
   'observed_bits':8,'mach_width':'NOT_RECORDED','atomicity':'UNKNOWN',
   'source_member':r['member'],'line':r['source_line'],'label_ru':ann['label_ru'] if ann else '',
   'label_evidence':ann['evidence_level'] if ann else '',
   'previous_write_seq':w['seq'] if w else '', 'previous_write_tick':w['tick'] if w else '',
   'previous_write_pc':w['pc'] if w else '', 'last_observed_write_read_value_match':r['same_value_after_last_observed_write']}
def matching_fixture(pack,fix,role):
 f=fix['runs'][role];members=pack['files'];n=0
 def verify(row):
  nonlocal n
  q,t,pc,k,a,v,m,line=row
  data=members[m].splitlines()[line-1].decode().split(';')
  need((int(data[0]),int(data[1]),hx(data[2]),data[3],hx(data[4]),int(data[5]))==(q,t,hx(pc),k,hx(a),v),'ARCHIVE_FIXTURE_ROW_MISMATCH')
  n+=1
 for p in f['adc0_windows']:
  for key in ('applied','adc_sample','result_completion'):
   if p[key]:verify(p[key])
  for e in p['result_read_bytes']:verify(e)
 for e in f['memory_rows']:verify(e)
 return n
def main():
 p=argparse.ArgumentParser(description=__doc__)
 p.add_argument('--index',required=True,type=Path);p.add_argument('--archive-fixture',required=True,type=Path);p.add_argument('--out',required=True,type=Path)
 p.add_argument('--fresh-run-set',type=Path);p.add_argument('--archive-control',type=Path);p.add_argument('--archive-treatment',type=Path)
 args=p.parse_args()
 index=attachment(args.index,SIG);fix=attachment(args.archive_fixture,FIX)
 need(index['profile']['rom_sha256']==ROM and index['profile']['mask_sha256']==MASK and set(index['entries'])==set(PC_ROLE),'PC_INDEX_PROFILE')
 fresh=bool(args.fresh_run_set)
 if fresh:
  need(not args.archive_control and not args.archive_treatment,'ONE_SOURCE_MODE')
  root=args.fresh_run_set; receipt=decode(rd(root/'run_set.json',65536))
  need(receipt['rom_sha256']==ROM and receipt['mask_sha256']==MASK and receipt['worker_sha256']==WORKER and receipt['bridge_sha256']==BRIDGE and receipt['originals_exact'] is True,'RUN_SET_PROFILE')
  packs={n:bundle(root/n) for n in ('control_A1','control_A2','treatment_ABA')}
  for n,p in packs.items():
   r=receipt['runs'][n]
   need((r['run_id'],r['export_sha256'],r['receipt_sha256'],r['source_mode'])==(p['run_id'],p['capture_sha256'],p['receipt_sha256'],'FRESH_STOCK_B25_VM'),'RUN_SET_RECEIPT_BINDING')
  need(len({p['run_id'] for p in packs.values()})==3 and all(p['capture_sha256'] not in {r['archive_sha256'] for r in fix['runs'].values()} for p in packs.values()),'REUSED_FRESH_RUN')
  aa=native_roles(packs['control_A1']);need(len(aa)==14 and aa==native_roles(packs['control_A2'])==receipt['control_a_a_sha256'],'CONTROL_A_A')
  negative=receipt['wrong_profile_negative'];need(negative is None or negative['status']=='REJECTED_BEFORE_WORKER_START','NEGATIVE_PROFILE_RECEIPT')
 else:
  need(args.archive_control and args.archive_treatment,'ARCHIVED_PAIR_REQUIRED')
  packs={'control_A1':bundle(args.archive_control),'treatment_ABA':bundle(args.archive_treatment)}
  for lane,role in [('control_A1','control'),('treatment_ABA','treatment')]:
   known=fix['runs'][role];a=packs[lane]
   need((a['run_id'],a['capture_sha256'],a['receipt_sha256'])==(known['run_id'],known['archive_sha256'],known['receipt_sha256']),'ARCHIVED_PAIR_IDENTITY')
  negative=None
 a=packs['control_A1'];b=packs['treatment_ABA'];A=a['scenario'];T=b['scenario']
 need(A['steps']==[] and len(T['steps'])==2 and {k:A[k] for k in A if k!='steps'}=={k:T[k] for k in T if k!='steps'},'START_SCENARIO_MISMATCH')
 q=[(str(x['cycle']),'ADC',str(x['adc_channel']),str(x['raw10'])) for x in T['steps']]
 for x in q:need(x[2]=='0' and tape(b).count(x)==1,'ADC0_TREATMENT_INPUT')
 need([x for x in tape(b) if x not in q]==tape(a),'ONLY_ADC0_DIFFERENCE')
 aa=adc_apply(a);bb=adc_apply(b);need(len(aa)==1 and len(bb)==3 and bb[0]['value']==aa[0]['value']==bb[2]['value'] and bb[1]['value']!=aa[0]['value'],'ADC0_APPLY_A_B_A')
 early=bb[1]['tick'];return_t=bb[2]['tick']
 aa_seq=scope_events(a);bb_seq=scope_events(b)
 pre={}
 for n in (LIFE,ADC,RAM):
  f=[x for x in aa_seq[n] if x[1]<early];g=[x for x in bb_seq[n] if x[1]<early]
  need(f==g,'PRE_TREATMENT_OBSERVATIONS_DIFFER');pre[n]=len(f)
 need([x for x in a['map'] if x['tick']<early]==[x for x in b['map'] if x['tick']<early],'PRE_TREATMENT_MAP_DIFFER')
 windows={name:[adc_window(pack,e['tick']) for e in bb] for name,pack in [('control_A1',a),('treatment_ABA',b)]}
 need([x['sample']['value'] for x in windows['treatment_ABA']]==[e['value'] for e in bb] and all(x['sample']['value']==aa[0]['value'] for x in windows['control_A1']),'ADC0_WINDOWS')
 p_base=windows['treatment_ABA'][1]['completion_model_event']['tick']
 p_return=windows['treatment_ABA'][2]['completion_model_event']['tick']
 mem={name:chronological_ram(x,index) for name,x in packs.items()}
 obs_a=mem['control_A1'][0];obs_b=mem['treatment_ABA'][0]
 earliest={addr:short_pair(obs_b,next_event(obs_b,p_base,addr,'w','E0AE')) for addr in ('457C','457D')}
 for adr in ('457C','457D'):
  need(earliest[adr]['consumer_C35E_read_of_observed_byte'] is not None,'EXPECTED_SCOPED_READ_MISSING')
 working={}
 for role,rows in [('control',obs_a),('treatment',obs_b)]:
  w=[]
  for addr in ('008C','008D'):
   first=next_event(rows,p_base,addr,'w','E0C1')
   load=next((r for r in rows if r['kind']=='r' and r['pc']=='E271' and r['address']==addr and first and
              r['previous_observed_write'] and r['previous_observed_write']['seq']==first['seq']),None)
   if first:w.append({'address':addr,'write':first,'first_same_byte_read_in_digital_load':load,
     'causal_transfer_from_457C_D_to_this_address':'NOT_DEMONSTRATED'})
  working[role]=w
 top=min(v['write']['tick'] for v in earliest.values())
 later=max(v['consumer_C35E_read_of_observed_byte']['tick'] for v in earliest.values())
 t_end=min(a['profile']['terminal']['terminal_tick'],b['profile']['terminal']['terminal_tick'])
 boundaries=[('PRE_B',early-1),('B_APPLIED',early),('B_ADC_COMPLETE',p_base),('FIRST_SCOPED_PUBLICATION',top),('READ_AFTER_OBSERVED_WRITE',later),
             ('RETURN_A_APPLIED',return_t),('RETURN_ADC_COMPLETE',p_return),('COMMON_END',t_end)]
 boundaries=sorted(boundaries,key=lambda x:x[1])
 cmp=[]
 for name,t in boundaries:
  for address in ADDR:
   c,age1=asof(obs_a,t,address);d,age2=asof(obs_b,t,address)
   cmp.append({'boundary':name,'common_model_tick':t,'address':address,'control_byte':c['value'] if c else None,'control_source_tick':c['tick'] if c else None,'control_source_seq':c['seq'] if c else None,
      'control_age_model_ticks':age1,'treatment_byte':d['value'] if d else None,'treatment_source_tick':d['tick'] if d else None,'treatment_source_seq':d['seq'] if d else None,
      'treatment_age_model_ticks':age2,'comparison':'SAME' if c and d and c['value']==d['value'] else 'DIFFERENT' if c and d else 'UNOBSERVED',
      'meaning':'LATEST_OBSERVED_BYTE_WRITE_AT_OR_BEFORE_BOUNDARY_NOT_RAM_SNAPSHOT'})
 moves={}
 for addr in ('457C','457D'):
  u=next_event(obs_b,p_return,addr,'w','E0AE')
  initial,age=asof(obs_b,early-1,addr)
  v,age2=asof(obs_b,t_end,addr)
  cv,cage=asof(obs_a,t_end,addr)
  need(u and initial and v and cv,'RETURN_EVIDENCE_MISSING')
  moves[addr]={'before_B_last_seen_write':evref(initial),'first_write_after_A_conversion':evref(u),'equals_before_B_on_first_write':initial['value']==u['value'],
    'last_treatment_write_asof_common_end':evref(v),'last_control_write_asof_common_end':evref(cv),'equals_control_asof_common_end':v['value']==cv['value']}
 # Map summaries have no per-operand join to W/R in RAM. Compare them only as a separately observed lane.
 context={}
 for name,c in [('control_A1',a),('treatment_ABA',b)]:
  context[name]={table:next((x for x in c['map'] if x['tick']>=later and x['table']==table and
    x['kind']==kind),None) for table,kind in [('F0FC','base_map_q8_8'),('F8C4','table_read_f8c4')]}
 matched=sum(matching_fixture(pack,fix,role) for pack,role in [(a,'control'),(b,'treatment')])
 forged={'rom_sha256':'0'*64,'mask_sha256':MASK}
 sample=next(x for x in b['events'][RAM] if x['pc']=='E0AE')
 need(label(sample,forged,index) is None and label({**sample,'kind':'C'},event_profile(b),index) is None,'PC_LABEL_WRONG_CONTEXT')
 need(label({'pc':'DAB8','kind':'C','address':'0002'},event_profile(b),index) is None and label(sample,event_profile(b),index) is not None,'MODEL_EVENT_PC_SHOULD_NOT_ATTRIBUTED')
 out=args.out;out.mkdir(mode=0o700,exist_ok=False)
 writej(out/'adc0_test_report.json',{
  'schema':'motronic405.stock-adc0-ram-differential.v1','analysis_execution':'READ_ONLY_SAVED_LOG_ANALYSIS_NO_VM_STARTED_BY_ANALYZER',
  'capture_provenance':'THREE_FRESH_STOCK_B25_VM_LOCAL_LAUNCHES' if fresh else 'ARCHIVE_ONLY_NO_NEW_VM',
  'profile':event_profile(b),'index_sha256':SIG,'archive_fixture_sha256':FIX,'historical_fixture_matching_exact_rows':matched,
  'controls_equal_native_roles':14 if fresh else None,'initial_state_basis':'SAME_STOCK_RESET_AND_CONFIG_A_A_PLUS_PRE_B_OBSERVABLE_PREFIX_NO_FULL_RAM_SNAPSHOT',
  'pre_B_equal_rows_by_member':pre,'wrong_profile_launch_gate':negative,'wrong_profile_or_non_instruction_label_negative':'PASS',
  'run_receipts':{k:{p:v[p] for p in ('run_id','capture_sha256','receipt_sha256')} for k,v in packs.items()},
  'adc0_treatment_applied':[evref(x) for x in bb],'conversion_windows':windows,'ram_counts':{k:v[1] for k,v in mem.items()},
  'first_processed_publications_and_loads':earliest,'separate_working_load_publications_and_reads':working,'return_to_A':moves,'common_model_tick_boundaries':cmp,
  'map_context_separate_lane':context,
  'proved':'CONTROLLED_ADC0_A_B_A_AND_OBSERVED_RAM_BYTE_WRITES_AND_LATER_MATCHING_READS',
  'first_unproved_full_map_edge':'NO_SAME_CALL_OPERAND_LINEAGE_FROM_C35E_OR_E271_TO_IDENTIFIED_MAP_CONSUMER',
  'calibration_application_latency_measured':False,'machine_operation_width':'NOT_RECORDED','atomicity':'UNKNOWN',
  'physical_measurement':False,'causality_of_one_single_adc_sample_to_ram_write':'UNKNOWN_LUT_AGGREGATION'})
 csv_out(out/'01_Ram_Observed_Events.csv',[r for n,(rows,_) in mem.items() for r in flat_events(n,rows)])
 csv_out(out/'02_Aligned_Boundaries.csv',cmp)
 csv_out(out/'03_Map_Observations_Separate_Lane.csv',[{'lane':n,**x} for n,c in [('control_A1',a),('treatment_ABA',b)] for x in c['map']])
 print(json.dumps({'status':'PASS_SCOPED_RAM_CHAIN_MAP_EDGE_UNPROVEN','fresh':fresh,'controls':14 if fresh else None,'archive_fixture_rows_matched':matched,
  'writes_and_reads':{k:[v['write']['tick'],v['write']['value'],v['consumer_C35E_read_of_observed_byte']['tick']] for k,v in earliest.items()},
  'return_first':{k:v['first_write_after_A_conversion']['value'] for k,v in moves.items()},
  'return_end_matches_control':{k:v['equals_control_asof_common_end'] for k,v in moves.items()},
  'pre_B':pre,'published_ram_scope':ADDR},ensure_ascii=False))
if __name__=='__main__':main()

