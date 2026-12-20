#!/usr/bin/env python3
"""Verify the same-run stock load-to-map operand witness.  Reads files, never starts a VM."""
import argparse,bisect,copy,csv,hashlib,io,json
from pathlib import Path
ROM='57302f5be00760fae50a1a4e033a19ba7206b0709201f44d5e21f086f4536822'
MASK='5923ed1baf97bf52dcd9b01f62e9414239412af846ad310ae63c539a473e61b8'
PINS={0xe271:'4f6916008c40',0xe277:'0d0140',0xe27c:'8f01724440',0xe28f:'c301d04440',
 0xe294:'113a',0xe296:'b30162463b',0xe29b:'a301ce4442',0xe2a0:'4842403c',0xe2c1:'6c3a3c',
 0xe2c4:'770161463d',0xe2c9:'c70161463d',0xe2ce:'a43e42',0xe2e8:'c301ce4442',
 0xbeb1:'a301ce441c',0xbeb6:'9d321c',0xbeb9:'c4d21c',0x9a52:'efe89b',
 0x3640:'a21b48',0x3654:'646e4c',0x3657:'a24c4c',0x36a9:'b25051',0x9a55:'4c481e1c'}
ROUTE=[0xe271,0xe277,0xe27a,0xe27c,0xe281,0xe283,0xe288,0xe28f,0xe294,0xe296,0xe29b,0xe2a0,
 0xe2a4,0xe2a6,0xe2ab,0xe2c1,0xe2c4,0xe2c9,0xe2ce,0xe2d1,0xe2e8]
WINDOW=(2700000,2900000)
LANES=['control_A1','control_A2','treatment_ABA']
AA=[20,25,33,43,55,63,74,84,94,103,113,125,135,144,150,160]
BB=[20,30,40,52,64,78,92,106,120,134,148,162]
def ok(x,msg):
 if not x:raise ValueError(msg)
def sha(b):return hashlib.sha256(b).hexdigest()
def H(v):return f'{v:04X}'
def rd(p,n=4*1024*1024):
 ok(p.is_file() and 0<p.stat().st_size<=n,'FILE_BOUNDS');return p.read_bytes()
def rows(b,head):
 r=csv.DictReader(io.StringIO(b.decode('ascii')),delimiter=';',strict=True)
 ok(r.fieldnames==head,'CSV_HEADER')
 out=list(r)
 ok(all(set(e)==set(head) and all(v is not None for v in e.values()) for e in out),'CSV_COLUMNS')
 return out
SHEAD='step tick_before tick_fetch tick_after fetched requested_pc fetched_pc ppc_after next_pc'.split()
BHEAD='seq step tick phase ppc requested_addr effective_addr kind old_raw value_raw'.split()
def pack(e):
 return {'seq':e['seq'],'step':e['step'],'tick':e['tick'],'pc':H(e['pc']),'address':H(e['addr']),'value':e['value'],'kind':e['kind'],'phase':e['phase']}
def word(events):return sum(e['value']<<(8*i) for i,e in enumerate(events))
class Trace:
 def __init__(self,name,ss,bb):
  self.name=name;self.ss={}; self.by={};self.w={};self.b={}
  steps=rows(ss,SHEAD);prev=None
  for e in steps:
   a={k:(int(v,16) if k.endswith('_pc') or k=='ppc_after' else int(v)) for k,v in e.items()}
   s=a['step']
   ok(a['fetched']==1 and a['fetched_pc']==a['ppc_after'] and WINDOW[0]<=a['tick_before']<WINDOW[1] and
      a['tick_before']<=a['tick_fetch']<a['tick_after'],'RETIRED_SCOPE')
   if prev:ok(s==prev['step']+1 and a['tick_before']==prev['tick_after'],'STEP_COVERAGE')
   self.ss[s]=a;prev=a
  prev_tick=0
  for i,x in enumerate(rows(bb,BHEAD),1):
   a={k:int(x[k]) for k in ('seq','step','tick')}
   a.update(pc=int(x['ppc'],16),requested=int(x['requested_addr'],16),addr=int(x['effective_addr'],16),
     kind=x['kind'],phase=x['phase'],value=int(x['value_raw']),old=int(x['old_raw']))
   s=self.ss[a['step']]
   ok(a['seq']==i and a['tick']>=prev_tick and s['tick_before']<=a['tick']<=s['tick_after'] and
      a['kind'] in ('R','W') and a['phase'] in ('ENTRY','OP') and 0<=a['value']<=255 and 0<=a['old']<=255,'BYTE_STREAM')
   if a['phase']=='OP':
    ok(s['fetched_pc']==a['pc'] and s['tick_fetch']<=a['tick'],'OPERAND_RETIREMENT')
   else:ok(a['tick']<=s['tick_fetch'],'ENTRY_ATTRIBUTION')
   self.by.setdefault(a['step'],[]).append(a)
   self.b[a['seq']]=a
   if a['kind']=='W':self.w.setdefault(a['addr'],[]).append(a)
   prev_tick=a['tick']
  self.ws={a:[e['seq'] for e in v] for a,v in self.w.items()}
 def pc(self,step):return self.ss[step]['fetched_pc']
 def ev(self,s,k,a,n=1):
  out=[]
  for i in range(n):
   got=[e for e in self.by.get(s,[]) if e['phase']=='OP' and e['kind']==k and e['addr']==a+i and e['requested']==a+i]
   ok(len(got)==1,f'EXACT_OPERAND_{self.name}_{s}_{H(a+i)}')
   out.append(got[0])
  return out
 def source(self,e):
  valid=self.b.get(e['seq'])
  ok(valid==e and e['kind']=='R' and e['phase']=='OP' and e['requested']==e['addr'],'CONSUMER_EVENT_IDENTITY')
  w=self.w.get(e['addr'],[])
  z=bisect.bisect_left(self.ws.get(e['addr'],[]),e['seq'])-1
  ok(z>=0 and w[z]['phase']=='OP' and w[z]['requested']==e['addr'] and w[z]['value']==e['value'],'MISSING_EXACT_PRIOR_WRITE')
  return w[z]
 def transfer(self,reads,writes,edge,proof):
  ok(len(reads)==len(writes) and len(reads)>0,'OPERAND_WIDTH')
  for r,w in zip(reads,writes):
   ok(self.source(r)==w,'WRONG_LATEST_WRITER:'+edge)
   proof.append({'role':edge,'writer':pack(w),'reader':pack(r)})
 def segment(self,s,e):
  return list(range(s,e+1))
 def nth(self,seq,pc):
  f=[s for s in seq if self.pc(s)==pc];ok(len(f)==1,f'UNIQUE_PC_{self.name}_{H(pc)}');return f[0]
 def t(self,s):return self.ss[s]['tick_fetch']

def from_files(root,lane,m):
 w=root/'evidence'/lane/'worker_outputs'
 s=rd(w/'operand_steps.csv');b=rd(w/'operand_bytes.csv')
 e=m['runs'][lane]['new_passive_observer_rows']
 for n,r in [('operand_steps.csv',s),('operand_bytes.csv',b)]:
  ok(e[n]=={'sha256':sha(r),'bytes':len(r),'rows':len(r.splitlines())-1},'CAPTURE_HASH_OR_COUNT')
 ok(len(m['runs'][lane]['native_role_hashes_identical_to_published_tester'])==12,'BASELINE_ROLE_COUNT')
 for k,h in m['runs'][lane]['native_role_hashes_identical_to_published_tester'].items():
  ok(k.startswith('observed/') and sha(rd(w/Path(k).name))==h,'BASELINE_OUTPUT_DIVERGENCE')
 return Trace(lane,s,b)
def lookup(t):
 calls=[s for s in t.ss if t.pc(s)==0x9a52 and 2866000<=t.t(s)<2866900]
 call,=calls
 end=next(s for s in t.ss if s>call and t.pc(s)==0x9a55)
 between=t.segment(call,end)
 ok(t.ss[call]['next_pc']==0x363d and t.pc(end-1) in (0x36a5,0x369b) and t.ss[end-1]['next_pc']==0x9a55
    and all(t.pc(s)!=0x9a52 for s in between[1:]),'WRONG_CALL_RETURN_PAIR')
 d=t.nth([s for s in between if any(e['addr']==0x8228 and e['kind']=='R' for e in t.by.get(s,[]))],0x3640)
 pointer=t.nth([s for s in between if any(e['addr']==0xf904 and e['kind']=='R' for e in t.by.get(s,[]))],0x3657)
 rd2=t.nth([s for s in between if any(e['addr']==0xd2 and e['kind']=='R' for e in t.by.get(s,[]))],0x36a9)
 rcd=t.nth([s for s in between if any(e['addr']==0xcd and e['kind']=='R' for e in t.by.get(s,[]))],0x36a9)
 ok(call<d<pointer<rcd<rd2<end,'MAP_ROLE_ORDER')
 ok(word(t.ev(d,'R',0x1a,2))==0x8228 and word(t.ev(d,'R',0x8228,2))==0x2036,'DESCRIPTOR_POINTER_B25')
 add=t.nth(t.segment(d,pointer),0x3654)
 ok(word(t.ev(add,'R',0x6e,2))==0xf8ce and word(t.ev(add,'R',0x4c,2))==(0x2036&0x1ffe),'TABLE_SLOT_SOURCE')
 ok(word(t.ev(add,'W',0x4c,2))==0xf904 and word(t.ev(pointer,'R',0x4c,2))==0xf904 and
    word(t.ev(pointer,'R',0xf904,2))==word(t.ev(pointer,'W',0x4c,2))==0xf0fc,'TABLE_POINTER_NOT_F0FC')
 ok(not any(e['kind']=='R' and e['addr']==0xd3 and e['phase']=='OP' for s in between for e in t.by.get(s,[])),'D3_NOT_MAP_AXIS')
 return call,end,d,add,pointer,rcd,rd2
def positive_filter(t,prod,store,rom):
 seg=t.segment(prod,store)
 ok([t.pc(s) for s in seg]==ROUTE and all(t.ss[s]['requested_pc']==t.pc(s) for s in seg) and
    all(t.ss[s]['next_pc']==t.pc(s+1) for s in seg[:-1]),'UNEXPECTED_LOAD_FILTER_EXECUTED_ROUTE')
 ins={t.pc(s):s for s in seg};proof=[]
 def er(pc,a,n=1):return t.ev(ins[pc],'R',a,n)
 def ew(pc,a,n=1):return t.ev(ins[pc],'W',a,n)
 def xfer(r,ra,w,wa,n,why):
  ok(ra==wa,'EDGE_ADDRESS_MISMATCH')
  t.transfer(er(r,ra,n),ew(w,wa,n),why,proof)
 input_r=er(0xe271,0x8c,2);pub=[t.source(e) for e in input_r]
 ok(all(e['pc']==0xe0c1 for e in pub) and pub[0]['step']==pub[1]['step'],'WORKING_RAW_ORIGIN')
 t.transfer(input_r,pub,'working_RAW_actual_publication_to_E271_operand',proof)
 r8c=word(input_r);base=word(er(0xe271,0x68,2));k_address=base+0x16
 ok(k_address==0xea16,'STOCK_MULTIPLIER_ADDRESS')
 k=int.from_bytes(rom[k_address-0x8000:k_address-0x8000+2],'little')
 multiply=word(ew(0xe271,0x40,4))
 ok(multiply==r8c*k and k==43478,'E271_MULTIPLY')
 xfer(0xe277,0x40,0xe271,0x40,4,'E271_multiply_to_shift')
 doubled=word(ew(0xe277,0x40,4));ok(doubled==2*multiply,'E277_SHIFT')
 xfer(0xe27c,0x40,0xe277,0x40,4,'shift_to_division')
 divisor=word(er(0xe27c,0x4472,2))
 X,remaining=divmod(doubled,divisor);ok(word(ew(0xe27c,0x40,2))==X and word(ew(0xe27c,0x42,2))==remaining,'E27C_DIVISION')
 ok(X<word(er(0xe283,0x44d2,2)),'CLAMP_PATH')
 xfer(0xe28f,0x40,0xe27c,0x40,2,'parallel_unfiltered_44D0_publication')
 ok(word(ew(0xe28f,0x44d0,2))==X,'E28F_PARALLEL_D0')
 xfer(0xe2a0,0x40,0xe27c,0x40,2,'unfiltered_division_result_is_direct_filter_input')
 Y=word(er(0xe29b,0x44ce,2))
 ok(X>=Y and word(ew(0xe29b,0x42,2))==Y,'PRIOR_FILTER_WORD')
 prev_ce=[t.source(e) for e in er(0xe29b,0x44ce,2)]
 ok(all(e['pc']==0xe2e8 for e in prev_ce) and prev_ce[0]['step']==prev_ce[1]['step'],'PRIOR_CE_OBSERVED')
 t.transfer(er(0xe29b,0x44ce,2),prev_ce,'previous_filter_CE_state_in_same_run',proof)
 xfer(0xe2a0,0x42,0xe29b,0x42,2,'filter_prior_R42_copy_to_subtraction')
 delta=X-Y;ok(word(ew(0xe2a0,0x3c,2))==delta,'DIFFERENCE')
 weight=word(er(0xe296,0x4662));ok(word(ew(0xe294,0x3a))==0 and word(ew(0xe296,0x3b))==weight,'WEIGHT_SOURCE')
 xfer(0xe2c1,0x3a,0xe294,0x3a,1,'weight_lower_zero')
 xfer(0xe2c1,0x3b,0xe296,0x3b,1,'weight_loaded_from_stock_state')
 xfer(0xe2c1,0x3c,0xe2a0,0x3c,2,'filter_difference_to_product')
 ok(word(ew(0xe2c1,0x3c,4))==256*delta*weight,'SCALE_PRODUCT')
 xfer(0xe2c4,0x3d,0xe2c1,0x3d,1,'product_low_fraction_to_residual_addition')
 oldrem=word(er(0xe2c4,0x4661));frac=delta*weight
 ok(frac%256+oldrem<=255 and word(ew(0xe2c4,0x3d))==frac%256+oldrem,'RESIDUAL_NO_CARRY_BRANCH')
 xfer(0xe2c9,0x3d,0xe2c4,0x3d,1,'fraction_to_new_residual')
 new,rem=divmod(256*Y+oldrem+frac,256)
 ok(word(ew(0xe2c9,0x4661))==rem,'RESIDUAL_STORE')
 xfer(0xe2ce,0x3e,0xe2c1,0x3e,2,'product_integral_fraction_to_filter_sum')
 xfer(0xe2ce,0x42,0xe29b,0x42,2,'filter_prior_state_to_final_sum')
 ok(word(ew(0xe2ce,0x42,2))==new,'FILTER_SUM')
 xfer(0xe2e8,0x42,0xe2ce,0x42,2,'filter_sum_to_published_CE')
 ok(word(ew(0xe2e8,0x44ce,2))==new,'CE_PUBLICATION')
 return {'proof':proof,'working_RAW_R8C':r8c,'r8c_writer':pack(pub[0]),'e271_R8C':pack(input_r[0]),'K_ROM':k,
 'K_provenance':'pinned stock ROM at observed base plus indexed displacement; no separate K bus event captured',
 'RPM_divisor_RAW':divisor,'unfiltered_R40_44D0':X,'previous_CE':Y,'previous_CE_writer':pack(prev_ce[0]),
 'filter_weight':weight,'previous_residue':oldrem,'filter_CE':new,'new_residue':rem}

def proof_lane(t,rom):
 call,end,desc,add,pointer,cdstep,d2step=lookup(t)
 actual_read=t.ev(d2step,'R',0xd2);d2write=t.source(actual_read[0]);publish=d2write['step']
 ok(d2write['pc']==0xbeb9 and t.pc(publish-1)==0xbeb6 and t.pc(publish-2)==0xbeb1,'D2_PUBLISHER_SEQUENCE')
 ok(all(t.ss[s]['next_pc']==t.pc(s+1) for s in [publish-2,publish-1]),'D2_PUBLISHER_CONTROL_FLOW')
 CEread=t.ev(publish-2,'R',0x44ce,2);w=[t.source(e) for e in CEread]
 ok(all(e['pc']==0xe2e8 for e in w) and w[0]['step']==w[1]['step'],'ACTUAL_FILTER_WRITER')
 store=w[0]['step'];E271=max(s for s in t.ss if s<store and t.pc(s)==0xe271)
 result=positive_filter(t,E271,store,rom);proof=result.pop('proof')
 t.transfer(CEread,w,'same_run_CE_actual_writer_to_division_input',proof)
 ok(word(CEread)==result['filter_CE'],'CE_VALUE')
 t.transfer(t.ev(publish-1,'R',0x1c,2),t.ev(publish-2,'W',0x1c,2),'CE_copy_to_DIVUB_50',proof)
 t.transfer(t.ev(publish,'R',0x1c),t.ev(publish-1,'W',0x1c),'quotient_to_D2_publication',proof)
 q,rem=divmod(result['filter_CE'],50)
 ok(word(t.ev(publish-1,'W',0x1c))==q and word(t.ev(publish-1,'W',0x1d))==rem and word(t.ev(publish,'W',0xd2))==q,'D2_DIVUB')
 t.transfer(actual_read,[d2write],'exact_last_D2_publication_to_F0FC_operand_36A9',proof)
 ok(word(t.ev(d2step,'W',0x51))==q,'D2_OBSERVED_OPERAND_VALUE')
 cd=word(t.ev(cdstep,'R',0xcd));ok(word(t.ev(cdstep,'W',0x51))==cd,'CD_OBSERVED_OPERAND_VALUE')
 t.transfer(t.ev(pointer,'R',0x4c,2),t.ev(add,'W',0x4c,2),'F0FC_descriptor_slot_address_same_call',proof)
 rr=[e for n in range(call,end) for e in t.by.get(n,[]) if e['kind']=='R' and e['phase']=='OP' and 0xf11c<=e['addr']<0xf1dc]
 a=bisect.bisect_right(AA,cd)-1;b=bisect.bisect_right(BB,q)-1
 cell_expected={0xf11c+(a+i)*12+b+j for i in (0,1) for j in (0,1)}
 ok({e['addr'] for e in rr}==cell_expected and all(e['value']==rom[e['addr']-0x8000] for e in rr),'ACTUAL_F0FC_NEIGHBOR_READS')
 ret=t.ev(end,'R',0x48,2);last=[t.source(r) for r in ret]
 ok(all(call<e['step']<end and e['pc'] in (0x36a2,0x3697) for e in last) and
     all(0x363d<=t.pc(s)<=0x3740 for s in t.segment(min(e['step'] for e in last),end-1)),'MAP_SAME_CALL_RESULT')
 t.transfer(ret,last,'selected_F0FC_call_result_into_9A55',proof)
 result.update({'map_id':'F0FC','lookup_call_step':call,'lookup_call_tick':t.t(call),'descriptor_read_tick':t.t(desc),
  'pointer_read_tick':t.t(pointer),'D2_writer':pack(d2write),'D2_operand':pack(actual_read[0]),
  'D2_RAW':q,'D2_residue_for_DIVUB50':rem,'CD_RAW':cd,'CD_operand':pack(t.ev(cdstep,'R',0xcd)[0]),
  'cells_observed':{H(e['addr']):e['value'] for e in rr},'cell_reads':list(map(pack,rr)),
  'map_result_R48_RAW_Q8_8':word(ret),'return_consumer_9A55_tick':t.t(end),
  'pointer_from_stock_slot':list(map(pack,t.ev(pointer,'R',0xf904,2))),
  'detailed_operand_source_edges':proof,
  'out_of_scope':['physical_units','effects_on_other_maps','single_ADC_conversion_to_averaged_publication','physical_ECU_or_transport']})
 return result

def negative(a,b,ap,bp):
 checks={}
 def test(n,f):
  try:f()
  except ValueError:checks[n]='REJECTED'
  else:raise ValueError('NEGATIVE_ACCEPTED:'+n)
 ra=a.b[ap['D2_operand']['seq']]; wa=a.b[ap['D2_writer']['seq']]
 orig=a.ev(ra['step'],'R',0xd2)[0];e={**orig,'addr':0xd3,'requested':0xd3}
 # Control D2/D3 equal numerically. Full byte-event identity still fails for fabricated source.
 equal_d3=[x for x in a.w[0xd3] if x['seq']<ra['seq']][-1]
 ok(equal_d3['value']==ra['value'],'EQUAL_D3_CONTROL_REQUIRED')
 test('same_control_RAW_88_but_wrong_D3_operand',lambda:a.transfer([e],[equal_d3],'wrong_axis',[]))
 stale=[e for e in a.w[0xd2] if e['seq']<wa['seq'] and e['value']==ra['value'] and e['phase']=='OP'][-1]
 test('stale_D2_writer_same_value',lambda:a.transfer([ra],[stale],'stale',[]))
 xa=b.b[bp['D2_operand']['seq']]
 test('foreign_run_operand',lambda:a.transfer([xa],[wa],'foreign',[]))
 aa=a.b[ap['e271_R8C']['seq']];prev=a.source(aa)
 old=[x for x in a.w[0x8c] if x['seq']<prev['seq'] and x['value']==aa['value'] and x['phase']=='OP'][-1]
 test('stale_R8C_writer_same_value',lambda:a.transfer([aa],[old],'stale_input',[]))
 rr=b.b[bp['cell_reads'][0]['seq']]
 # Identical byte from the adjacent cell still is not the same witnessed operand.
 candidates=[x for x in bp['cell_reads'] if x['address']!=H(rr['addr']) and x['value']==rr['value']]
 ok(bool(candidates),'SAME_RAW_CELL_PAIR')
 fake={**rr,'addr':int(candidates[0]['address'],16),'requested':int(candidates[0]['address'],16)}
 test('equal_RAW_wrong_F0FC_cell',lambda:b.source(fake))
 phase={**xa,'phase':'ENTRY'}
 test('interrupt_entry_as_instruction_operand',lambda:b.source(phase))
 return checks

def main():
 q=argparse.ArgumentParser(description=__doc__)
 for n in ('run','rom','mask','out'):q.add_argument('--'+n,required=True,type=Path)
 p=q.parse_args();rom=rd(p.rom,32768);mask=rd(p.mask,8192)
 ok(sha(rom)==ROM and sha(mask)==MASK,'WRONG_ORIGINAL_PROFILE')
 m=json.loads(rd(p.run/'witness_run_manifest.json',65536))
 ok((m['rom_sha256'],m['mask_sha256'])==(ROM,MASK) and m['watch_model_ticks']==list(WINDOW) and m['no_rom_changes'] and
    m['no_physical_ecu'] and m['no_external_transport'] and set(m['runs'])==set(LANES),'CAPTURE_PROFILE')
 for a,known in PINS.items():
  b,base=(rom,0x8000) if a>=0x8000 else (mask,0x2000)
  expect=bytes.fromhex(known);ok(b[a-base:a-base+len(expect)]==expect,'EXACT_STOCK_OPCODE_SIGNATURE:'+H(a))
 traces={n:from_files(p.run,n,m) for n in LANES}
 ok(m['runs']['control_A1']['new_passive_observer_rows']==m['runs']['control_A2']['new_passive_observer_rows'],'CONTROL_STREAM_MISMATCH')
 lanes={n:proof_lane(traces[n],rom) for n in LANES}
 ok(lanes['control_A1']==lanes['control_A2'],'CONTROL_PROOF_MISMATCH')
 a=lanes['control_A1'];b=lanes['treatment_ABA']
 ok([(a[k],b[k]) for k in ('working_RAW_R8C','unfiltered_R40_44D0','filter_CE','D2_RAW','CD_RAW','map_result_R48_RAW_Q8_8')]
    ==[(409,653),(4445,7097),(4445,6060),(88,121),(50,50),(33322,33238)],'REPRODUCIBLE_DIFFERENCE')
 neg=negative(traces['control_A1'],traces['treatment_ABA'],a,b)
 p.out.mkdir()
 result={'schema':'motronic405-stock-load-to-F0FC-same-call-witness.v1','status':'PASS_SAME_RUN_WORKING_RAW_TO_EXACT_F0FC_D2_OPERAND',
  'profile':{'rom_sha256':ROM,'mask_sha256':MASK},'native_scope':'PASSIVE_STOCK_VM_FIXED_TIME_WINDOW',
  'past_archives_joined_as_same_run':False,'capture_lanes':{n:{'source_scenario_capture_sha256':m['runs'][n]['stock_input_capture_sha256'],'witness_roles':m['runs'][n]['new_passive_observer_rows']} for n in LANES},
  'baseline_output_roles_matched_per_lane':12,'control_A_A_extra_capture_roles_identical':2,
  'actual_path':'E0C1 R8C/R8D → E271 → shift/division R40 → E2A0/filtered CE → E2E8 44CE/44CF → BEB1/BEB6/BEB9 → 36A9 D2 operand in exact F0FC call',
  'prior_E271_is_not_substituted_for_exact_last_writer':True,
  'negative_tests':neg,'lanes':lanes,'analysis_runs_vm':False,'physical_measurements':0,'firmware_modifications':0}
 (p.out/'same_run_proof.json').write_text(json.dumps(result,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
 with (p.out/'operand_edges.csv').open('w',encoding='utf-8-sig',newline='') as f:
  w=csv.writer(f);w.writerow(['lane','role','write_seq','write_PC','write_tick','read_seq','read_PC','read_tick','address','observed_raw_byte'])
  for n,in_lane in lanes.items():
   for edge in in_lane['detailed_operand_source_edges']:
    x=edge['writer'];y=edge['reader'];w.writerow([n,edge['role'],x['seq'],x['pc'],x['tick'],y['seq'],y['pc'],y['tick'],y['address'],y['value']])
 print(json.dumps({'status':result['status'],'negative_tests':neg,'lanes':{n:{k:v[k] for k in ('working_RAW_R8C','unfiltered_R40_44D0','filter_CE','D2_RAW','CD_RAW','lookup_call_tick','map_result_R48_RAW_Q8_8','D2_operand')} for n,v in lanes.items()}},ensure_ascii=False))
if __name__=='__main__':main()

