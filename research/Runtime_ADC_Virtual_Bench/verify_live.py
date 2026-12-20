#!/usr/bin/env python3
"""Drive actual local 405 ADC runtime and compare to accepted batch cases."""
import argparse,csv,hashlib,json,os,select,subprocess,time
from pathlib import Path
PINS={'rom':'57302f5be00760fae50a1a4e033a19ba7206b0709201f44d5e21f086f4536822',
      'mask':'5923ed1baf97bf52dcd9b01f62e9414239412af846ad310ae63c539a473e61b8',
      'base_tape':'86f955220e8755488cc237c6e5392763c8af954d198df59e19954870ff4fa93a'}
def digest(p):return hashlib.sha256(Path(p).read_bytes()).hexdigest()
class Worker:
 def __init__(self,a,d):
  self.d=d;d.mkdir();self.buf=b'';self.last=0;self.next=1;self.log=(d/'host_ndjson.log').open('w')
  self.err=(d/'worker.log').open('w')
  self.p=subprocess.Popen([str(a.worker.resolve()),str(a.rom.resolve()),str(a.mask.resolve()),
                           str((a.batch_base/'scenario.csv').resolve()),str(d.resolve()),'36000000'],
                           stdin=subprocess.PIPE,stdout=subprocess.PIPE,stderr=self.err,bufsize=0)
  self.log.write('# sent=command / recv=VM-created response\n')
  try:
   h=self.read()
   if h!={'status':'READY','protocol':'motronic405-adc-live-v1','model_cycle':0,'horizon':36000000}:raise RuntimeError('worker handshake')
  except BaseException:
   self.close();raise
 def read(self):
  until=time.monotonic()+20
  while b'\n' not in self.buf:
   if len(self.buf)>=4096:raise RuntimeError('oversized worker reply')
   left=until-time.monotonic()
   if left<=0 or not select.select([self.p.stdout],[],[],left)[0]:raise RuntimeError('worker reply lost; no retry')
   x=os.read(self.p.stdout.fileno(),4096-len(self.buf))
   if not x:raise RuntimeError('worker exited; no retry')
   self.buf+=x
  line,self.buf=self.buf.split(b'\n',1)
  if time.monotonic()>=until or self.buf:raise RuntimeError('expired or unsolicited worker data')
  self.log.write('recv '+line.decode('ascii')+'\n');self.log.flush()
  return json.loads(line)
 def cmd(self,op,*args,id=None,expect):
  if id is None:id=self.next;self.next+=1
  s=' '.join(map(str,[op,id,*args]))+'\n'
  self.log.write('sent '+s);self.log.flush()
  self.p.stdin.write(s.encode('ascii'));self.p.stdin.flush()
  x=self.read()
  assert x['status']==expect and x['id']==id,(op,x,expect)
  assert type(x['model_cycle']) is int and x['model_cycle']>=self.last
  self.last=x['model_cycle'];return x
 def close(self):
  self.p.stdin.close()
  try:self.p.wait(timeout=1)
  except subprocess.TimeoutExpired:self.p.terminate();self.p.wait(timeout=1)
  self.p.stdout.close();self.err.close();self.log.close()
FILES=['trace.csv','speed.csv','exchange.csv','adc_conversions.csv','bus_outputs.csv','maps.csv','engine_status.csv','diagnostics.csv']
def rows(p):return list(csv.DictReader(p.open(),delimiter=';'))
def demo(a):
 if any(digest(p)!=PINS[k] for k,p in [('rom',a.rom),('mask',a.mask),('base_tape',a.batch_base/'scenario.csv')]):
  raise ValueError('different pinned accepted inputs')
 a.out.mkdir(exist_ok=False)
 for label,golden in [('control',a.batch_base),('runtime_adc',a.batch_adc)]:
  edit=label=='runtime_adc';newval=777 if edit else 400;d=a.out/label
  w=Worker(a,d)
  try:
   initial=w.cmd('STATUS',expect='STATUS');assert initial['model_cycle']==0 and initial['adc'][0]['sample_raw10'] is None
   at=w.cmd('RUN',17000000,expect='REACHED');assert 17000000<=at['model_cycle']<17000080 and at['adc'][0]['sample_raw10']==400
   at=w.cmd('STEP',18000000,0,newval,expect='QUEUED');reqid=at['id'];assert at['pending']==1 and at['applied']==0
   assert w.cmd('STEP',18000000,0,999,expect='SLOT_CONFLICT')['pending']==1
   w.cmd('STEP',18000000,0,900,id=reqid,expect='REPLAY_REJECTED')
   w.cmd('STEP',16000000,0,900,expect='RANGE_REJECTED')
   w.cmd('STEP',36000000,0,900,expect='RANGE_REJECTED')
   w.cmd('STEP',19000000,8,900,expect='RANGE_REJECTED')
   w.cmd('FINISH',expect='NOT_AT_HORIZON')
   if not edit:w.cmd('STEP',18000002,0,400,expect='QUEUED')
   during=w.cmd('RUN',18550000,expect='REACHED')
   assert during['pending']==0 and during['adc'][0]['sample_raw10']==newval
   assert (during['applied'],during['sampled'],during['superseded'])==((1,1,0) if edit else (2,1,1))
   w.cmd('RUN',36000000,expect='REACHED')
   ending=w.cmd('FINISH',expect='SEALED_STOCK')
   assert w.p.wait(timeout=1)==0
  finally:w.close()
  for f in FILES:
   assert (d/f).read_bytes()==(golden/f).read_bytes(),(label,f,digest(d/f),digest(golden/f))
  def same_summary(p):return [f for f in (p/'summary.txt').read_text().split() if not f.startswith('events=')]
  assert same_summary(d)==same_summary(golden)
  audit=rows(d/'adc_requests.csv')
  first=next(x for x in audit if x['event']=='FIRST_ADC_SAMPLE')
  assert int(first['actual_cycle'])==18007430 and first['observed_raw']==str(newval)
  assert [x['event'] for x in audit]==(
    ['QUEUED','APPLIED','FIRST_ADC_SAMPLE'] if edit else
    ['QUEUED','QUEUED','APPLIED','SUPERSEDED_NO_SAMPLE','APPLIED','FIRST_ADC_SAMPLE'])
  if edit:
   assert [(x['target_cycle'],x['actual_cycle'],x['requested_raw']) for x in audit[1:]]==[
    ('18000000','18000000','777'),('18000000','18007430','777')]
   assert int(ending['maf_457c_raw'])==1665 and int(ending['effective_r8c_raw'])==544
  print(label,len(FILES),'byte-identical batch outputs','first sampled',first['actual_cycle'],first['observed_raw'],
        'final 457C RAW',ending['maf_457c_raw'],'stock sealed')
 # Same exact 36M tape may not be silently extended one million clocks.
 for label,horizon,raw,marker in [('truncated_tape',37000000,b'','finite HSI event horizon'),
                                  ('oversized_command',36000000,b'x'*129+b'\\n','oversized local command')]:
  bad=a.out/label;bad.mkdir()
  rejected=subprocess.run([str(a.worker.resolve()),str(a.rom.resolve()),str(a.mask.resolve()),
     str((a.batch_base/'scenario.csv').resolve()),str(bad.resolve()),str(horizon)],input=raw,capture_output=True,timeout=5)
  assert rejected.returncode!=0 and marker in rejected.stderr.decode('ascii')
  if label=='truncated_tape':assert not rejected.stdout
  else:assert b'SEALED_STOCK' not in rejected.stdout
  print(label,'rejected')
def main():
 p=argparse.ArgumentParser(description=__doc__)
 for k in ('worker','rom','mask','batch-base','batch-adc','out'):p.add_argument('--'+k,type=Path,required=True)
 demo(p.parse_args())
if __name__=='__main__':main()
