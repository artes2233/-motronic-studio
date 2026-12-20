"""Archive-only conversion of ENGINE-01. No ECU or transport integration."""
import base64,csv,hashlib,io,json,math,zipfile,argparse
from decimal import Decimal,InvalidOperation
from pathlib import Path
SHA='e96ea8834f0694ac589aae6520de8e8775b65673b1d32638f4fac72f3e6de59c'
SCHEMA='motronic405.synthetic-plant-share/v1'
STEP_NS=10_000_000
MEMBER_SHA={'scenario.csv':'eb9a9a8d4805f7eeac7238a3ad243e6d8a3bffca4a6f9e6d9bcba4e6297fb5eb','feedback.csv':'3889b9f87158775c4c98784de74c684a3e79a6ef8b19f8064774eb3fad978afc'}
SPEC={
 'scenario.csv': {'rows':2000,'columns':'time_s,rpm,coolant_c,filling,air_kg_s,combustion_nm,friction_nm,load_nm,starter_nm,net_nm,angle_rad'.split(','),'initial_rpm':0},
 'feedback.csv': {'rows':1500,'columns':'time_s,fixed_rpm,mock_feedback_rpm,load_nm'.split(','),'initial_rpm':900}}
FIELDS={
 'rpm':('rpm','end_state'),'coolant_c':('degC','end_state'),'filling':('1','end_state'),
 'air_kg_s':('kg/s','mixed_start_speed_end_filling'),'combustion_nm':('N*m','step_calculation'),
 'friction_nm':('N*m','start_state_calculation'),'load_nm':('N*m','step_input'),
 'starter_nm':('N*m','step_input'),'net_nm':('N*m','step_calculation'),'angle_rad':('rad','end_state'),
 'fixed_rpm':('rpm','end_state_fixed_branch'),'mock_feedback_rpm':('rpm','end_state_mock_branch')}
def digest(b):return hashlib.sha256(b).hexdigest()
def rows(name,raw):
 spec=SPEC[name]; reader=csv.reader(io.StringIO(raw.decode('utf-8'),newline=''),strict=True)
 if next(reader,None)!=spec['columns']:raise ValueError('HEADER')
 out=[]
 for i,r in enumerate(reader,1):
  if len(r)!=len(spec['columns']):raise ValueError('ROW_WIDTH')
  try: d=[Decimal(v) for v in r]
  except InvalidOperation as e: raise ValueError('NUMBER') from e
  if not all(v.is_finite() for v in d):raise ValueError('NONFINITE')
  end=i*STEP_NS
  if abs(d[0]*1_000_000_000-end)>1:raise ValueError('CLOCK')
  vals=dict(zip(spec['columns'][1:],r[1:])); nums=dict(zip(spec['columns'][1:],d[1:]))
  if any(nums[k]<0 for k in ('rpm','fixed_rpm','mock_feedback_rpm','air_kg_s') if k in nums):raise ValueError('NEGATIVE')
  if 'filling' in nums and not 0<=nums['filling']<=1:raise ValueError('FILLING')
  rec={'seq':i,'t_start_ns':end-STEP_NS,'t_end_ns':end,'source_time_s':r[0],'values':vals}
  if name=='scenario.csv':rec['air_speed_basis_rpm']=str(spec['initial_rpm']) if i==1 else out[-1]['values']['rpm']
  out.append(rec)
 if len(out)!=spec['rows']:raise ValueError('ROW_COUNT')
 return out

def build(archive):
 archive=Path(archive); data=archive.read_bytes()
 if digest(data)!=SHA:raise ValueError('SOURCE_SHA')
 with zipfile.ZipFile(io.BytesIO(data)) as z:
  if z.testzip() is not None:raise ValueError('CRC')
  docs={}
  for name in SPEC:
   raw=z.read(name); docs[name]={'sha256':digest(raw),'bytes':len(raw),'encoding':'base64','payload':base64.b64encode(raw).decode(),'records':rows(name,raw)}
 return {'manifest':{'schema':SCHEMA,'source_mode':'synthetic_plant_archive','physical_measurement':False,'ecu_execution':False,'time_domain':'independent_model_time_per_file','step_ns':STEP_NS,'source_archive_sha256':SHA,'source_archive_name':'Motronic_M50_Engine_Model_01.zip','map_marker':None,'field_semantics':{k:{'unit':v[0],'phase':v[1]} for k,v in FIELDS.items()}},'files':docs}

def _require_exact_int(obj,key):
 if type(obj.get(key)) is not int:raise ValueError('INTEGER_TYPE:'+key)

def _require_record_ints(records,count):
 if not isinstance(records,list) or len(records)!=count:raise ValueError('PROJECTION')
 for record in records:
  if not isinstance(record,dict):raise ValueError('PROJECTION')
  for key in ('seq','t_start_ns','t_end_ns'):_require_exact_int(record,key)

def validate(doc):
 m=doc['manifest']; expected={'schema':SCHEMA,'source_mode':'synthetic_plant_archive','physical_measurement':False,'ecu_execution':False,'time_domain':'independent_model_time_per_file','step_ns':STEP_NS,'source_archive_sha256':SHA,'source_archive_name':'Motronic_M50_Engine_Model_01.zip','map_marker':None,'field_semantics':{k:{'unit':v[0],'phase':v[1]} for k,v in FIELDS.items()}}
 if m!=expected or m['physical_measurement'] is not False or m['ecu_execution'] is not False:raise ValueError('MANIFEST')
 _require_exact_int(m,'step_ns')
 if set(doc)!= {'manifest','files'} or set(doc['files'])!=set(SPEC):raise ValueError('FILES')
 for name,f in doc['files'].items():
  if set(f)!={'sha256','bytes','encoding','payload','records'} or f['encoding']!='base64':raise ValueError('FILE_SCHEMA')
  raw=base64.b64decode(f['payload'],validate=True)
  if digest(raw)!=f['sha256'] or len(raw)!=f['bytes']:raise ValueError('DIGEST')
  if f['sha256']!=MEMBER_SHA[name]:raise ValueError('MEMBER_SOURCE_SHA')
  _require_record_ints(f['records'],SPEC[name]['rows'])
  if rows(name,raw)!=f['records']:raise ValueError('PROJECTION')
 return True

def main():
 p=argparse.ArgumentParser();p.add_argument('source');p.add_argument('output');a=p.parse_args();d=build(a.source);validate(d);Path(a.output).write_text(json.dumps(d,ensure_ascii=False,separators=(',',':'))+'\n',encoding='utf-8')
if __name__=='__main__':main()
