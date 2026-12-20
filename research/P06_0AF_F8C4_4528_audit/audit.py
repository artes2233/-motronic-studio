import csv,io,zipfile,hashlib,json,bisect,sys,collections,pathlib
sha=lambda x:hashlib.sha256(x).hexdigest()
root=pathlib.Path(sys.argv[1]);out=pathlib.Path(sys.argv[2]);out.mkdir(exist_ok=True,parents=True)
with zipfile.ZipFile(root) as z: b=z.read('inputs44/Motronic_405_P04_Rev21_Warm_ADC_MUX_Variants_v1.zip')
assert sha(b)=='87ad7e33a8ed575811a4f5a6c641c2abc37a485c3100f492a39b3c28154dc689'
w=zipfile.ZipFile(io.BytesIO(b));assert w.testzip() is None
manifest=[l.split(maxsplit=1) for l in w.read('SHA256SUMS').decode().splitlines() if l.strip()];assert all(sha(w.read(n.strip()))==h for h,n in manifest)
parse=lambda n:list(csv.DictReader(io.StringIO(w.read(n).decode()),delimiter=';'))
obs=w.read('observe.cpp');assert b'if(p==0x935e)map(t,"table_read_f8c4",p,0x82ca,0xf8c4,w(0x48),w(0x54));' in obs;assert b'if(p==0x937d)map(t,"filter_store_4528",p,0x82ca,0xf8c4,w(0x48),w(0x4528));' in obs
report={'source_sha256':sha(b),'manifest_entries':len(manifest),'observer_sha256':sha(obs),'runs':[],'scope':'Archived VM post-step values with pre-step tick labels; trace samples pre-step. No new execution or physical units.'}
for n in sorted(x for x in w.namelist() if x.endswith('/maps.csv')):
 run=n.rsplit('/',1)[0];v=run.split('/')[0];rom=w.read(v+'.bin');rows=parse(n);trace=parse(run+'/trace.csv');reads=[r for r in rows if r['kind']=='table_read_f8c4'];stores=[r for r in rows if r['kind']=='filter_store_4528'];assert len(reads)==len(stores)
 ticks=[int(r['cycle']) for r in stores];lat=[];diff=0
 for i,(r,s) in enumerate(zip(reads,stores)):
  t,u=int(r['cycle']),int(s['cycle']);assert t<u and (i+1==len(reads) or u<int(reads[i+1]['cycle']));assert r['pc']=='935e' and s['pc']=='937d';assert all(r[k]==s[k] for k in ('axis_d2','axis_cd','axis_c9','descriptor_raw','table_ptr','result_q8_8'));assert r['result_q8_8']==r['consumer_before_or_after'];lat.append(u-t);diff+=s['result_q8_8']!=s['consumer_before_or_after']
 # Independent streaming join and binary-search join, with equal-tick exclusion.
 c=collections.Counter();eq=[];j=-1
 for r in trace:
  t=int(r['cycles']);i=bisect.bisect_left(ticks,t)-1
  while j+1<len(ticks) and ticks[j+1]<t:j+=1
  assert i==j
  if i<0:c['before_first']+=1;continue
  if i+1<len(ticks) and ticks[i+1]==t:
   c['equal_tick_excluded']+=1;eq.append({'tick':t,'sample':r['4528'],'previous_store':stores[i]['consumer_before_or_after'],'same_tick_post':stores[i+1]['consumer_before_or_after']});continue
  assert r['4528']==stores[i]['consumer_before_or_after'],(run,t);c['matched']+=1
 report['runs'].append({'run':run,'rom_sha256':sha(rom),'map_csv_sha256':sha(w.read(n)),'trace_csv_sha256':sha(w.read(run+'/trace.csv')),'pc935e_bytes':rom[0x135e:0x1362].hex(),'pc937d_bytes':rom[0x137d:0x1382].hex(),'pairs':len(reads),'different_raw':diff,'delay_min':min(lat),'delay_max':max(lat),'delay_histogram':dict(sorted(collections.Counter(lat).items())),'trace':dict(c),'equal_tick':eq})
report['totals']={k:sum(r[k] for r in report['runs']) for k in ('pairs','different_raw')};report['totals']['matched']=sum(r['trace']['matched'] for r in report['runs']);report['totals']['equal_tick_excluded']=sum(r['trace'].get('equal_tick_excluded',0) for r in report['runs']);(out/'report.json').write_text(json.dumps(report,indent=2)+'\n');print(json.dumps(report['totals']));print('manifest',len(manifest),'PASS; two join methods agree')
