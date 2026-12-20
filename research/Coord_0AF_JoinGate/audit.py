"""Host-only compatibility gate; no firmware execution. Python 3.9+."""
import csv, hashlib, io, json, sys, zipfile
from pathlib import Path
from collections import Counter, defaultdict

def sha(b): return hashlib.sha256(b).hexdigest()
PINS={
'CPU50':('Motronic_405_CPU50_Observation_Recovery.zip','df84e98dc9e8553014df1f392868b07ca7b9964d01aabaa9799f21aa7e6d8f01'),
'ADC35':('Motronic_P02_ADC35_Timing_Evidence.zip','ad6e768b698bc71323f94216f5c8aa1dbce20e933b54d2f25131635ae811ef67'),
'ADC0_33':('Motronic_P04_ADC0_33_Archive_Evidence.zip','7f2b2213d0269d6a8271e5f7dc1aff0a6fdf2611f80636126363a3ef856d3c9d'),
'WinScenario64':('Motronic_405_P01_WinScenario64_Offline.zip','10b0eb1e6cde86ce61bca237fd8e26301cbdc90a3cec8e9836072940e065f3b2')}
def read(z,n,sep=','):return list(csv.DictReader(io.StringIO(z.read(n).decode('utf-8-sig')),delimiter=sep))
def require(ok,msg):
 if not ok:raise ValueError(msg)
def unique(rows,key):
 d={}
 for r in rows:
  k=key(r);require(k not in d,'duplicate '+str(k));d[k]=r
 return d
def main(folder):
 z={}
 for k,(n,h) in PINS.items():
  p=folder/n;require(sha(p.read_bytes())==h,'archive SHA mismatch '+k);z[k]=zipfile.ZipFile(p);require(z[k].testzip() is None,'CRC '+k)
 cpu=read(z['CPU50'],'reconstructed.csv');p04=read(z['ADC0_33'],'result2/observations.csv');adc=read(z['ADC35'],'sources.csv')
 p04idx=unique(p04,lambda r:(r['trace_member_sha256'],r['tick']))
 cpuidx=unique([r for r in cpu if r['kind']=='passive_host_sample'],lambda r:(r['source_sha256'],r['tick'],r['address_hex']))
 adcs=defaultdict(set)
 for r in adc:
  if r['member'].endswith('adc_conversions.csv'):adcs[r['sha256']].add(r['run'])
 profiles={};matched_p04=set();matched_cpu=set()
 for profile in ('base','adc','rpm'):
  env=json.loads(z['WinScenario64'].read(f'WinScenario64/examples/ARCHIVE_{profile}.m405.json'));m=env['manifest'];b=env['files']['trace.csv'].encode();h=sha(b)
  require(h==m['files']['trace.csv']['sha256'],'trace SHA');require(len(b)==m['files']['trace.csv']['bytes'],'trace size');require(m['physical_measurement'] is False,'not physical')
  rows=list(csv.DictReader(io.StringIO(b.decode()),delimiter=';'));unique(rows,lambda r:r['cycles']);fields=Counter();pfields=Counter();linked=Counter();unknown=0
  for r in rows:
   t=r['cycles'];k=(h,t);q=p04idx[k];matched_p04.add(k);require(q['rom_sha256']==m['inputs_sha256']['rom'],'ROM mismatch');require(q['snapshot_pc'].lower()==r['pc_hex'].lower(),'observer PC mismatch')
   for dest,src in {'lut_457C':'457C','effective_R8C':'R8C','reserve_44CC':'44CC','flag_4006_raw':'4006','44D0':'44D0','44CE':'44CE','D2':'D2','44D8':'44D8','4472':'4472','B6':'B6'}.items():
    require(int(q[dest])==int(r[src]),'P04 mismatch');pfields[src]+=1
   for f in ('4006','44CC','457C','44D0','44DE','4114','4643','4472','44CE','44D8','4649','400E','46CE','4526','4528','452A','452C'):
    ck=(h,t,f);c=cpuidx[ck];matched_cpu.add(ck);require(c['rom_sha256']==m['inputs_sha256']['rom'],'CPU ROM mismatch');require(c['pc_context'].lower()==r['pc_hex'].lower(),'CPU observer PC mismatch');require(int(c['raw'])==int(r[f]),'CPU value mismatch');require(not c['firmware_access_tick'] and not c['last_change_tick'],'unsupported time claim');fields[f]+=1
   if q['adc_sample_tick']:
    require(int(q['adc_sample_tick'])<=int(t),'future ADC sample');s=adcs.get(q['adc_member_sha256'],set())
    if len(s)==1:linked[next(iter(s))]+=1
    else:unknown+=1
   else:unknown+=1
  profiles[profile]={'trace_sha256':h,'observations':len(rows),'cpu_fields_agree':sum(fields.values()),'p04_fields_agree':sum(pfields.values()),'adc35_sample_source_identity_only':dict(linked),'adc35_unlinked_or_no_sample':unknown,'observer_is_not_access':True,'physical_units':'UNKNOWN'}
 require(len(matched_p04)==len(p04idx),'unmatched P04');require(len(matched_cpu)==len(cpuidx),'unmatched CPU passive rows')
 # Negative test: even same tick/ROM, a wrong trace SHA cannot join.
 require(('0'*64,'0') not in p04idx,'bad source joined');require(('0'*64,'0','4472') not in cpuidx,'bad source joined')
 return {'task_id':'COORD-HOST-0AF-join-gate','passport_section':'0AF','input_sha256':{k:v[1] for k,v in PINS.items()},'profiles':profiles,'excluded_cpu_nonpassive_rows':len(cpu)-len(cpuidx),'new_vm_runs':0,'canonical_rows_added':0,'notes':'ADC35 link is member identity only, not an independent ADC event or firmware consumption proof. Existing archive data, no new model execution. No join across trace SHA.'}
if __name__=='__main__':print(json.dumps(main(Path(sys.argv[1])),indent=2))
