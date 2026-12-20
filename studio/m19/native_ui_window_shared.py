"""Bounded read-only window from the exact accepted ADC03 archive, based on Gemini proposal.
No VM, no network, model ticks and RAW only."""
import collections,gzip,hashlib,json,pathlib
ROOT=pathlib.Path(__file__).resolve().parent
SUM_SHA='a4d7cf5518220d9ea96a39a0cb231b7b39031adc54e2f8983bc13b3aea820eb6'
PINS=['run_id','rom_sha256','mask_sha256','source_archive_sha256','observer_archive_sha256','source_manifest_sha256','schema_version','time_basis','causal_basis','scenario_sha256','scenario_sha_status']
SERIES=('adc0_input','adc0_sample','ram_457c_write','ram_r8c_write','ram_457c_read','ram_r8c_read','adc_register_read','adjacent_only_observations')
def sha(b):return hashlib.sha256(b).hexdigest()
def bad(x):raise ValueError(x)
def downsample(rows,limit):
 # Keep actual first, last, global min/max (if defined) plus evenly sampled bucket extrema.
 if len(rows)<=limit:return rows
 selected={0,len(rows)-1}
 numeric=[i for i,r in enumerate(rows) if r['plot_raw'] is not None]
 if numeric:
  selected.add(min(numeric,key=lambda i:(rows[i]['plot_raw'],i)))
  selected.add(max(numeric,key=lambda i:(rows[i]['plot_raw'],-i)))
 if len(selected)>limit:bad('POINT_BUDGET_BELOW_REQUIRED_EXTREMA')
 remaining=limit-len(selected)
 if remaining:
  candidates=[i for i in range(1,len(rows)-1) if i not in selected]
  if len(candidates)<=remaining:selected.update(candidates)
  else:
   for j in range(remaining):selected.add(candidates[j*len(candidates)//remaining])
 return [rows[i] for i in sorted(selected)]
def window(gz_path,summary_path,start,end,fields=None,max_points=400):
 sb=pathlib.Path(summary_path).read_bytes()
 if sha(sb)!=SUM_SHA:bad('SUMMARY_SHA')
 sm=json.loads(sb)
 return _window_trusted(gz_path,sm,start,end,fields,max_points)
def _window_trusted(gz_path,sm,start,end,fields=None,max_points=400,extra_pins=()):
 pins=PINS+list(extra_pins)
 if type(start) is not int or type(end) is not int or start<0 or end<start or end-start>5_000_000:bad('WINDOW_INVALID_OR_TOO_LARGE')
 if type(max_points) is not int or not 4<=max_points<=2000:bad('POINT_LIMIT_4_TO_2000')
 fields=tuple(fields if fields is not None else SERIES[:6])
 if len(fields)!=len(set(fields)) or any(k not in SERIES for k in fields):bad('UNKNOWN_OR_DUPLICATE_SERIES')
 gp=pathlib.Path(gz_path);h=hashlib.sha256()
 with gp.open('rb') as f:
  for chunk in iter(lambda:f.read(1<<20),b''):h.update(chunk)
 if h.hexdigest()!=sm['gzip_sha256']:bad('GZIP_SHA')
 h=hashlib.sha256();ct=collections.Counter();pairs=collections.Counter();seq=0;prev=-1
 buckets={k:[] for k in fields}
 with gzip.open(gp,'rb') as f:
  for l in f:
   h.update(l);r=json.loads(l);seq+=1
   if r['seq']!=seq or r['cycles']<prev:bad('SEQ_OR_CLOCK')
   if any(r.get(k)!=sm.get(k) for k in pins):bad('FOREIGN_RUN_OR_PINS')
   prev=r['cycles'];nk=r['native_kind'];addr=r['address_hex'];ct[nk]+=1
   pst=r['pair_status'];pr=r.get('pair_role');w=r.get('word_le_u16')
   if pr=='LOW':pairs[pst]+=1
   if not start<=prev<=end:continue
   key=None;rv=None;ch=None
   if nk=='A' and int(addr,16)==0:key='adc0_input';rv=r['value_raw'];ch=0
   elif nk=='S' and (int(addr,16)&7)==0:key='adc0_sample';rv=r['value_raw'];ch=0
   elif nk=='R':key='adc_register_read';rv=r['value_raw']
   elif nk in ('w','r') and pst=='SAME_PC_CYCLE_BYTE_PAIR' and pr=='LOW' and addr in ('457c','8c'):
    key='ram_'+('457c' if addr=='457c' else 'r8c')+('_write' if nk=='w' else '_read');rv=w
   elif nk in ('w','r') and pst=='ADJACENT_ONLY_NOT_WORD' and pr=='LOW':key='adjacent_only_observations';rv=None
   if key in buckets:
    buckets[key].append({k:r.get(k) for k in ('seq','cycles','native_kind','stage','address_hex','pc_hex','value_raw','word_le_u16','raw_bytes_le','pair_status','pair_atomicity','partner_seq','source_member','source_member_sha256','source_line','causal_basis','time_basis')}|{'plot_raw':rv,'adc_channel':ch,'units_status':'RAW_ONLY','is_new_sample':nk=='S'})
 if h.hexdigest()!=sm['jsonl_sha256'] or seq!=sm['events'] or dict(ct)!=sm['counts'] or pairs['SAME_PC_CYCLE_BYTE_PAIR']!=sm['same_pc_cycle_pairs'] or pairs['ADJACENT_ONLY_NOT_WORD']!=sm['adjacent_only_pairs']:bad('FULL_STREAM_VALIDATION')
 out={}
 for k,rows in buckets.items():
  selected=downsample(rows,max_points)
  out[k]={'raw_matching_count':len(rows),'returned_count':len(selected),'downsampled':len(selected)<len(rows),'status':'OBSERVED' if rows else 'NO_OBSERVATION_IN_WINDOW','points':selected}
 return {'schema':'motronic_studio_adc03_window.v1','window':{'start_model_cycle':start,'end_model_cycle':end,'max_points_per_series':max_points},'source':{k:sm.get(k) for k in pins+['jsonl_sha256','gzip_sha256']},'validated_events':seq,'series':out,'complete_source_verified':True,'interpolation':'NONE'}
if __name__=='__main__':
 for label,a,b in [('step_up',12_000_000,12_200_000),('step_down',24_000_000,24_200_000)]:
  result=window(ROOT/'native_full_export.jsonl.gz',ROOT/'native_full_summary.json',a,b,max_points=50)
  p=ROOT/f'{label}_window.json';p.write_text(json.dumps(result,indent=2)+'\n')
  print(label,{k:v['raw_matching_count'] for k,v in result['series'].items()})
