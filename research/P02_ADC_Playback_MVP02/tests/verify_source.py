import csv,io,json,sys,zipfile,hashlib,pathlib
root=pathlib.Path(__file__).resolve().parents[1]
d=json.loads((root/'dist/adc-fixture.json').read_bytes());n=0;q=0
with zipfile.ZipFile(sys.argv[1]) as z:
 assert hashlib.sha256(pathlib.Path(sys.argv[1]).read_bytes()).hexdigest()==d['sourceSha']
 for name,r in d['runs'].items():
  flat={s[5]:(ch,s) for ch,arr in enumerate(r['samples']) for s in arr}; assert len(flat)==9435
  for i,x in enumerate(csv.DictReader(io.StringIO(z.read(name+'/adc_conversions.csv').decode()),delimiter=';'),1):
   ch,s=flat[i]; assert ch==int(x['command'])%8 and s==[int(x['cycle']),int(x['raw10']),x['pc'],int(x['command']),int(x['selector']),i];n+=1
  req={s[2]:(ch,s) for ch,arr in enumerate(r['requests']) for s in arr}
  for i,line in enumerate(z.read(name+'.csv').decode().splitlines(),1):
   t,k,ch,v=line.split(';');
   if k=='ADC': assert req[i]==(int(ch),[int(t),int(v),i]);q+=1
  for member,field in [(name+'.csv','tapeSha'),(name+'/adc_conversions.csv','adcSha'),(name+'/trace.csv','traceSha')]:assert hashlib.sha256(z.read(member)).hexdigest()==r[field]
print(json.dumps({'status':'PASS','source_samples':n,'source_requests':q,'run_member_SHA':6}))
