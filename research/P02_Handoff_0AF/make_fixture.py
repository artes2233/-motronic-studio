"""Read-only projection of accepted P02 ADC35. No VM or transport."""
import csv, hashlib, io, json, sys, zipfile
from pathlib import Path
EXPECTED='ad6e768b698bc71323f94216f5c8aa1dbce20e933b54d2f25131635ae811ef67'
source=Path(sys.argv[1]); out=Path(sys.argv[2]); assert hashlib.sha256(source.read_bytes()).hexdigest()==EXPECTED
with zipfile.ZipFile(source) as z:
 assert z.testzip() is None
 def rows(name):
  matches=[n for n in z.namelist() if n.rsplit('/',1)[-1]==name]; assert len(matches)==1
  return list(csv.DictReader(io.StringIO(z.read(matches[0]).decode('utf-8-sig'))))
 requests=rows('request_to_sample.csv'); reads=rows('request_to_consumer.csv'); witnesses=rows('sample_to_consumer.csv')
def unique(rows,key):
 d={}
 for r in rows:
  k=key(r); assert k not in d; d[k]=r
 return d
ri=unique(reads,lambda r:(r['run'],r['request_id'],r['channel']))
wi=unique(witnesses,lambda r:(r['run'],r['consumer_sha256'],r['consumer_line']))
unique(requests,lambda r:(r['run'],r['id'],r['channel']))
def n(r,k): return int(r[k]) if r[k] else None
fixture=[]; later=0; old=0; consumed=0
for r in requests:
 k=(r['run'],r['id'],r['channel']); a=n(r,'applied_tick'); s=n(r,'sample_tick'); c=ri.pop(k,None)
 obj={'run_id':r['run'],'archive_sha256':r['archive_sha256'],'rom_sha256_reported':r['rom_sha256_reported'],'mask_sha256_reported':r['mask_sha256_reported'],'request_id':n(r,'id'),'channel':n(r,'channel'),'requested_raw10':n(r,'requested_raw'),'target_tick':n(r,'target_tick'),'applied_tick':a,'request_status':r['status'],'request_source':{'sha256':r['receipt_sha256'],'line':n(r,'applied_line')},'first_sample':None,'first_consumer':None,'superseded_tick':n(r,'superseded_tick')}
 if s is not None:
  assert a<=s and n(r,'sample_raw')==n(r,'requested_raw'); obj['first_sample']={'tick':s,'raw10':n(r,'sample_raw'),'pc':r['sample_pc'],'sha256':r['sample_sha256'],'line':n(r,'sample_line')}
 else: assert r['status']=='SUPERSEDED_NO_SAMPLE' and not c
 if c:
  w=wi[(r['run'],c['consumer_sha256'],c['first_read_line'])]; assert w['archive_sha256']==r['archive_sha256'] and w['rom_sha256_reported']==r['rom_sha256_reported']
  ss=n(w,'sample_tick'); p=n(w,'publication_tick'); t=n(w,'consumer_tick')
  assert a<=s<=ss<=p<=t and p-ss==328
  assert ss==n(c,'source_sample_tick_for_first_read') and t==n(c,'first_read_new_epoch_tick') and s==n(c,'first_sample_tick')
  assert n(w,'raw10')==n(r,'requested_raw')==n(c,'source_sample_raw10') and n(w,'raw8')==n(c,'source_raw8')==n(w,'raw10')//4
  assert w['address']==c['address'] and w['consumer_pc']==c['first_read_pc']
  obj['first_consumer']={'tick':t,'pc':w['consumer_pc'],'address_hex':w['address'],'raw8':n(w,'raw8'),'sha256':w['consumer_sha256'],'line':n(w,'consumer_line'),'source_sample':{'tick':ss,'raw10':n(w,'raw10'),'sha256':w['sample_sha256'],'line':n(w,'sample_line')},'source_publication':{'tick':p,'pc':w['publication_pc'],'sha256':w['publication_sha256'],'line':n(w,'publication_line')},'old_sample_reads_after_apply':n(c,'old_sample_reads_after_apply')}
  later+=ss>s; old+=n(c,'old_sample_reads_after_apply')>0; consumed+=1
 fixture.append(obj)
assert not ri and len(fixture)==27 and consumed==18
report={'status':'PASS','scope':'accepted archive projection, no new VM or physical evidence','records':len(fixture),'sampled':sum(x['first_sample'] is not None for x in fixture),'with_consumer':consumed,'consumer_source_later_than_first_sample':later,'with_old_reads_after_apply':old,'source_zip_sha256':EXPECTED}
out.write_text(json.dumps({'schema':'p02-handoff-fixture-v1','timebase':'model_ticks; independent per run','source':report,'records':fixture},ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
print(json.dumps(report,indent=2))
