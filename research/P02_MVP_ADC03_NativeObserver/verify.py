"""Independent read-only verifier for exact MVP-02 instrumented ABA receipt."""
import argparse,csv,hashlib,io,json,zipfile,collections
from pathlib import Path
EXPECTED='500f7b7acfc50fabc7f4dc3598d88916b7b283607549f53f3689fd10f55dff30'
ROM='57302f5be00760fae50a1a4e033a19ba7206b0709201f44d5e21f086f4536822'
MASK='5923ed1baf97bf52dcd9b01f62e9414239412af846ad310ae63c539a473e61b8'
KB='9410df21ce2de9c35907d7c37d6e58dbd66f0ca015321aa7831ceaedd260f42a'
FILES=('adc_lifecycle.csv','adc_result_reads.csv','adc_ram_access.csv')
def require(v,msg):
 if not v: raise ValueError(msg)
def sha(b):return hashlib.sha256(b).hexdigest()
def read_rows(b):return list(csv.DictReader(io.StringIO(b.decode('ascii')),delimiter=';'))
def parse_events(data):
 out=[]
 for name in FILES:
  for x in read_rows(data[name]):
   require(set(x)=={'seq','cycle','pc','kind','address_hex','value','aux'} and all(v is not None for v in x.values()),'schema')
   out.append((int(x['seq']),int(x['cycle']),int(x['pc'],16),x['kind'],int(x['address_hex'],16),int(x['value']),int(x['aux'])))
 return sorted(out)
def verify(data, z):
 e=parse_events(data); require([x[0] for x in e]==list(range(1,len(e)+1)),'sequence gap or duplicate')
 require(all(a[1]<=b[1] for a,b in zip(e,e[1:])),'time regression')
 counts=collections.Counter(x[3] for x in e); raw_result=None; pending=None; latest_complete=None; sample_rows=[]; high_reads=[]; early_reads=[]; applies=[]; state={}; ram_unknown=0; ram_known=0; words=[]; complete_deltas=collections.Counter(); finished=0
 for i,(seq,t,p,k,a,v,aux) in enumerate(e):
  if k=='Z':require(i==0 and v==0x7ff0,'unexpected reset');raw_result=v;pending=None;latest_complete=None
  elif k=='A':require(0<=a<8 and 0<=v<=1023 and t>=aux,'apply event invalid');applies.append((seq,t,p,a,v,aux))
  elif k=='S':
   require(pending is None and 0<=v<=1023,'sample overlap or raw range');pending=(seq,t,p,a,v,aux);sample_rows.append((t,p,a,aux,v))
  elif k=='B':require(pending is not None and t-pending[1]==16 and v==raw_result|8,'busy mismatch');raw_result=v
  elif k=='C':
   require(pending is not None and v==(pending[4]<<6)|(pending[3]&7),'completion/result mismatch');require(t-pending[1] in (182,316),'unexpected completion latency');complete_deltas[t-pending[1]]+=1;latest_complete=(pending,seq,t,p,v);pending=None;raw_result=v;finished+=1
  elif k=='R':
   require(a in (2,3) and 0<=v<=255 and aux!=15 and v==((raw_result>>(8*(a-2)))&255),'register read mismatch')
   if p==0xda8d:require(pending is not None and pending[3]&7==0 and a==2,'early read misclassified');early_reads.append((seq,t))
   if p==0xdabb:
    require(pending is None and latest_complete is not None and latest_complete[0][3]&7==0 and a==3,'ADC0 read not bound to completed sample');s,cs,ct,cp,cv=latest_complete; require(v==s[4]>>2,'ADC0 high byte mismatch');high_reads.append((s[0],s[1],s[4],cs,ct,seq,t,v))
  elif k in ('r','w'):
   require(a in (0x8c,0x8d,0x457c,0x457d) and 0<=v<=255,'RAM address/value')
   if k=='w':state[a]=v
   elif a in state:require(v==state[a],'RAM read mismatch');ram_known+=1
   else:ram_unknown+=1
   # same instruction word witness only, not noncontiguous byte observations
   if a in (0x8c,0x457c) and i+1<len(e):
    y=e[i+1]
    if y[:5]==(seq+1,t,p,k,a+1):words.append((seq,t,p,k,a,v+256*y[5]))
  else:raise ValueError('unexpected event '+k)
 original=read_rows(z.read('aba/adc_conversions.csv'))
 require(sample_rows==[(int(x['cycle']),int(x['pc'],16),int(x['command']),int(x['selector']),int(x['raw10'])) for x in original],'sample origin mismatch')
 tape=[(int(t),int(a),int(v)) for t,k,a,v in (l.split(';') for l in z.read('aba.csv').decode().splitlines()) if k=='ADC'];require([(x[5],x[3],x[4]) for x in applies]==tape,'apply tape mismatch')
 require(len(high_reads)==sum((x[2]&7)==0 for x in sample_rows),'missing ADC0 high result read')
 require(len(early_reads)==len(high_reads),'missing early read')
 require(finished+int(pending is not None)==len(sample_rows),'completion conservation')
 transitions=[]
 for ap in applies:
  if ap[3]!=0 or not ap[5]:continue
  seq,t,p,a,v,target=ap
  s=next(x for x in high_reads if x[1]>=t and x[2]==v)
  def word(k,pc,a,after):return next(x for x in words if x[1]>=after and x[2:5]==(pc,k,a))
  lw=word('w',0xe0ae,0x457c,t);ew=word('w',0xe0c1,0x8c,lw[1]);lr=word('r',0xc35e,0x457c,lw[1]);er=word('r',0xe271,0x8c,ew[1]);require(lw[5]==lr[5]==ew[5]==er[5],'word witness mismatch')
  old=next(x for x in words if t<=x[1]<lw[1] and x[2:5]==(0xc35e,'r',0x457c))
  transitions.append(dict(target_tick=target,apply_tick=t,apply_seq=seq,sample_tick=s[1],sample_seq=s[0],adc0_raw10=v,complete_tick=s[4],complete_seq=s[3],result_read_tick=s[6],result_read_seq=s[5],result_high_byte=s[7],previous_lut_read_tick=old[1],previous_lut_raw=old[5],lut_write_tick=lw[1],lut_write_seq=lw[0],lut_raw=lw[5],effective_write_tick=ew[1],effective_write_seq=ew[0],effective_raw=ew[5],lut_read_tick=lr[1],lut_read_seq=lr[0],effective_read_tick=er[1],effective_read_seq=er[0],lineage='ordered witnesses; no unique sample-to-filter dependency asserted'))
 return dict(status='PASS',events=len(e),counts=dict(counts),completion_latency=dict(complete_deltas),last_pending_sample=pending,adc0_high_reads=len(high_reads),early_reads=len(early_reads),ram_reads_with_prior_write=ram_known,ram_reads_initial_unknown=ram_unknown,word_witnesses=len(words),transitions=transitions)
def main():
 p=argparse.ArgumentParser();p.add_argument('archive',type=Path);p.add_argument('observed',type=Path);p.add_argument('--report',type=Path,required=True);p.add_argument('--negative',action='store_true');a=p.parse_args()
 require(sha(a.archive.read_bytes())==EXPECTED,'archive hash');z=zipfile.ZipFile(a.archive);require(z.testzip() is None,'CRC');manifest=z.read('SHA256SUMS').decode().splitlines();
 for line in manifest:
  h,f=line.split(maxsplit=1);require(sha(z.read(f.removeprefix('*').removeprefix('./')))==h,'member hash '+f)
 names=[x.removeprefix('aba/') for x in z.namelist() if x.startswith('aba/') and not x.endswith('/')];require(len(names)==9,'reference file count')
 for n in names:require((a.observed/n).read_bytes()==z.read('aba/'+n),'observer noninterference '+n)
 data={f:(a.observed/f).read_bytes() for f in FILES};out=verify(data,z);out.update(source_archive_sha=EXPECTED,rom_sha=ROM,mask_sha=MASK,kb44_sha=KB,reference_files_identical=names,manifest_entries=len(manifest),source_sha={f:sha(b) for f,b in data.items()},run_id='MVP-ADC-ABA-observer01',scope='VERIFIED_VM model-only; same archived scenario with added passive instrument')
 if a.negative:
  bads={};f=FILES[1];lines=data[f].splitlines(keepends=True)
  bads['dropped_read']={**data,f:b''.join(lines[:4]+lines[5:])};bads['duplicate_read']={**data,f:b''.join(lines[:4]+lines[3:])}
  bad=list(lines);fields=bad[3].decode().strip().split(';');fields[5]=str(int(fields[5])^1);bad[3]=(';'.join(fields)+'\n').encode();bads['corrupt_read']={**data,f:b''.join(bad)}
  f=FILES[0];lines=data[f].splitlines(keepends=True);i=next(i for i,l in enumerate(lines) if b';C;' in l);bad=list(lines);fields=bad[i].decode().strip().split(';');fields[5]=str(int(fields[5])^64);bad[i]=(';'.join(fields)+'\n').encode();bads['corrupt_completion']={**data,f:b''.join(bad)}
  results={}
  for name,bad in bads.items():
   try:verify(bad,z)
   except ValueError as x:results[name]=str(x)
   else:raise ValueError('negative accepted '+name)
  out['negative_tests']=results
 with a.report.open('x',encoding='utf-8') as f:json.dump(out,f,indent=2);f.write('\n')
 print(json.dumps(out,indent=2))
if __name__=='__main__':main()
