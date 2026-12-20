"""MVP-ADC-02: offline archive replay; no firmware execution or transport."""
import csv, hashlib, io, json, sys, zipfile, collections, bisect, importlib.util
from pathlib import Path
H=lambda b:hashlib.sha256(b).hexdigest()
ROOT='500f7b7acfc50fabc7f4dc3598d88916b7b283607549f53f3689fd10f55dff30'
GATE='1fcee8bf8367087102b255927e9dfedd3cc349bda8104e0d8d5d94c626b979a1'
TAPES={'base':'86f955220e8755488cc237c6e5392763c8af954d198df59e19954870ff4fa93a','aba':'86cce467f4b9054a3b1dce2d974d4c39b3dca37b380417f0b9b83743b2f415af'}
ADC={'base':'6899c425bc7f0db3dd218c64cdb109ced15ef03b81b042e32306510a25fa4ae3','aba':'d039888c8b37c635b2cd39fd0f34b65d4cf2408efa4952b7fa0da6e69ce7e58e'}
def require(ok,msg):
 if not ok: raise ValueError(msg)
def load(path,expected):
 require(H(path.read_bytes())==expected,'archive SHA mismatch')
 with zipfile.ZipFile(path) as z:
  require(z.testzip() is None,'CRC failure'); d={n:z.read(n) for n in z.namelist() if not n.endswith('/')};require(len(d)==sum(not n.endswith('/') for n in z.namelist()),'duplicate path')
 lines=d['SHA256SUMS'].decode().splitlines(); seen=set()
 for line in lines:
  h,n=line.split(maxsplit=1);n=n.removeprefix('./');require(n not in seen and H(d[n])==h,'member SHA mismatch');seen.add(n)
 require(seen==set(d)-{'SHA256SUMS'},'manifest coverage');return d,len(lines)
def rows(b):return list(csv.DictReader(io.StringIO(b.decode('ascii')),delimiter=';'))
def events(b):
 a=[[] for _ in range(8)]
 for line in b.decode('ascii').splitlines():
  t,k,c,v=line.split(';')
  if k=='ADC':a[int(c)].append((int(t),int(v)))
 return a
def check_raw(tape, rr):
 ev=events(tape);counts=collections.Counter();ambiguous=0;carried_other=0;prev=-1
 for i,r in enumerate(rr):
  t=int(r['cycle']);cmd=int(r['command']);sel=int(r['selector']);ch=cmd&7;raw=int(r['raw10']);require(t>prev,'tick order');prev=t
  # exact scheduled target vs sample; same-tick order not inferred.
  j=bisect.bisect_left([x[0] for x in ev[ch]],t)-1
  require(j>=0,'no prior input event');require(not any(x[0]==t for x in ev[ch]),'ambiguous same tick');require(raw==ev[ch][j][1],f'RAW mismatch row {i+2}')
  counts[ch]+=1;carried_other+=int(sel>=0 and ch!=7)
 return dict(channel_counts=dict(sorted(counts.items())),carried_selector_non_ch7=carried_other,rows=len(rr),same_tick_ambiguous=ambiguous)
def check_pair(a,b):
 require(len(a)==len(b),'row count');diff=collections.Counter();max_tick=0;first=None
 for x,y in zip(a,b):
  for k in ['pc','command','selector']:require(x[k]==y[k],'ordinal ADC structure mismatch')
  dt=int(y['cycle'])-int(x['cycle']);max_tick=max(max_tick,abs(dt));diff[dt]+=1
  if x['raw10']!=y['raw10']:
   require(int(y['command'])&7==0,'other channel RAW changed');require(12000000<int(y['cycle'])<24000000,'ADC0 outside ABA window');first=first or int(y['cycle'])
  elif int(y['command'])&7==0:require(not 12000000<int(y['cycle'])<24000000,'missing treatment RAW')
 return dict(ordinal_pairs=len(a),tick_delta_histogram=dict(sorted(diff.items())),max_absolute_tick_delta=max_tick,raw_changed=sum(x['raw10']!=y['raw10'] for x,y in zip(a,b)),first_changed_sample=first)
def main(root,gate,out):
 d,n=load(root,ROOT);g,m=load(gate,GATE);out.mkdir(exist_ok=False)
 # Execute exact verified Gate02 source, extend only the in-memory profile registry.
 scope={'__name__':'gate02'};exec(compile(g['cadence_gate.py'],'cadence_gate.py','exec'),scope);scope['PROFILES']['aba']=(TAPES['aba'],445,7672,8336)
 meta=json.loads(d['audit.json']);results={}; rr={}
 for name in ('base','aba'):
  t=d[name+'.csv'];b=d[name+'/adc_conversions.csv'];ex=d[name+'/exchange.csv'];require(H(t)==TAPES[name] and H(b)==ADC[name],'run identity');rr[name]=rows(b)
  r=scope['audit'](name,t,b,ex);require(r['status']=='STRUCTURE_CONSISTENT','Gate02 deviation');results[name]={'gate02':r,'independent_raw':check_raw(t,rr[name])}
 pair=check_pair(rr['base'],rr['aba']);receipts=[]
 for target,wanted in [(12000000,800),(24000000,400)]:
  ch0=[(i,r) for i,r in enumerate(rr['aba'],2) if int(r['command'])&7==0];before=[(i,r) for i,r in ch0 if int(r['cycle'])<target][-1];after=next((i,r) for i,r in ch0 if int(r['cycle'])>target);i,r=after
  require(int(r['raw10'])==wanted,'first sample value');require(int(r['cycle'])=={12000000:12007432,24000000:24007438}[target],'sample tick')
  receipts.append(dict(run_id='MVP-ROOT-ADC-ABA-01/aba',archive_sha256=ROOT,rom_sha256=meta['rom_sha256'],mask_sha256=meta['mask_sha256'],tape_sha256=TAPES['aba'],sample_member='aba/adc_conversions.csv',sample_member_sha256=ADC['aba'],sample_csv_line=i,target_tick=target,target_raw10=wanted,previous_sample_tick=int(before[1]['cycle']),previous_sample_raw10=int(before[1]['raw10']),sample_tick=int(r['cycle']),sample_pc=r['pc'],command=int(r['command']),channel=int(r['command'])&7,selector=int(r['selector']),sample_raw10=int(r['raw10']),target_to_sample_ticks=int(r['cycle'])-target,apply_tick='UNKNOWN',publication_tick='UNKNOWN',consumer_tick='UNKNOWN',consumer_pc='UNKNOWN',scope='archived VM ADC-start callback; not completed conversion or native consumer'))
 tests={}
 def reject(name,fn):
  try:fn()
  except ValueError as e:tests[name]='PASS: '+str(e)
  else:raise AssertionError(name+' accepted')
 reject('base_adc_under_aba_tape',lambda:check_raw(d['aba.csv'],rr['base']))
 reject('aba_adc_under_base_tape',lambda:check_raw(d['base.csv'],rr['aba']))
 reject('row_deletion',lambda:check_pair(rr['base'],rr['aba'][:400]+rr['aba'][401:]))
 x=[dict(r) for r in rr['aba']];x[400]['raw10']=str((int(x[400]['raw10'])+1)%1024);reject('raw_corruption',lambda:check_raw(d['aba.csv'],x))
 x=[dict(r) for r in rr['aba']];x[400]['selector']='7';reject('selector_corruption',lambda:check_pair(rr['base'],x))
 reject('wrong_gate_tape',lambda:scope['audit']('aba',d['base.csv'],d['aba/adc_conversions.csv'],d['aba/exchange.csv']))
 # deletion should independently fail old cadence algorithm on the newly admitted exact scenario
 lines=d['aba/adc_conversions.csv'].splitlines(keepends=True);r=scope['audit']('aba',d['aba.csv'],b''.join(lines[:401]+lines[402:]),d['aba/exchange.csv']);require(r['status']=='DEVIATION','gate deletion not detected');tests['gate_row_deletion']='PASS: '+str(len(r['errors']))+' errors'
 with (out/'receipts.csv').open('x',newline='',encoding='utf-8') as f:w=csv.DictWriter(f,fieldnames=list(receipts[0]));w.writeheader();w.writerows(receipts)
 report=dict(task='MVP-ADC-02',status='VERIFIED_HOST',root_sha256=ROOT,gate_sha256=GATE,manifest_checks={'root':n,'gate':m},results=results,pair=pair,receipts=receipts,negative_tests=tests,new_vm_runs=0,limits=['Gate02 profile extension only for exact ABA tape; unchanged cadence logic','ordinal comparison is not hardware causality','no exact apply/publication/consumer witness','no physical time scale'])
 (out/'report.json').write_text(json.dumps(report,indent=2)+'\n');print(json.dumps({'pair':pair,'negative_tests':tests,'receipts':receipts,'raw':{k:v['independent_raw'] for k,v in results.items()}},indent=2))
if __name__=='__main__':main(*map(Path,sys.argv[1:]))
