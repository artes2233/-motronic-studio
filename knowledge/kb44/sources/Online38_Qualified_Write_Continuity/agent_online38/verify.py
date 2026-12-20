import csv, hashlib, json, mmap, re, struct, sys
from pathlib import Path
p=Path(sys.argv[1] if len(sys.argv)>1 else Path(__file__).parent/'run')
rec=struct.Struct('<IQHHB')
def rows(path):return list(csv.DictReader(path.open(),delimiter=';'))
def filehash(path):
 h=hashlib.sha256()
 with path.open('rb') as f:
  for b in iter(lambda:f.read(1024*1024),b''):h.update(b)
 return h.hexdigest()
class Consumer:
 def __init__(self,last_seq,seed):
  self.expected=last_seq+1;self.cells=dict(seed);self.live=True
 def feed(self,event):
  if not self.live:return False
  s,t,pc,a,v=event
  if s!=self.expected:
   self.live=False;self.cells.clear();return False
  self.expected+=1
  if a in self.cells:self.cells[a]=v
  return True
report={}
for rom in ['b20','b25','cfaf']:
 d=p/rom
 summary=(d/'summary.txt').read_text()
 assert all(x in summary for x in ('status=client_done','software_resets=0','wd=0','overruns=0','collisions=0','ROM_check=PASS')),summary
 assert len(rows(d/'snapshot_read.csv'))==len(rows(d/'snapshot_issue.csv'))==339
 life=rows(d/'lifecycle.csv')
 boundaries=[int(r['cycle']) for r in life if r['event']=='next_generation']
 assert len(boundaries)==2 and boundaries[0]<boundaries[1]
 recv=rows(d/'snapshot_read.csv');issues=rows(d/'snapshot_issue.csv')
 oracle=[r for r in rows(d/'native_read.csv') if 0x4000<=int(r['address'],16)<0x6000]
 assert len(oracle)==8121
 start={};sample={};read_time={};receive={};epochs={};origin={};cur=0
 for co,si in zip(recv,issues):
  i,t=int(si['issue_cycle']),int(co['response_cycle']);ep=int(co['epoch'])
  assert co['epoch']==si['epoch'] and co['address']==si['address'] and co['length']==si['length']
  assert (int(si['seq'],16)+1)&255==int(co['seq'],16)
  bs=co['data_hex'].split()
  assert len(bs)==int(co['length'],16)
  for j,b in enumerate(bs):
   a=int(co['address'],16)+j;n=oracle[cur];cur+=1
   ntime=int(n['cycle']);v=int(b,16)
   assert a==int(n['address'],16) and int(n['value'],16)==v
   assert a not in start and i<ntime<=t
   start[a]=i;sample[a]=v;read_time[a]=ntime;receive[a]=t;epochs[a]=ep
 assert cur==8121
 mem=(d/'memory.bin').read_bytes()
 assert len(mem)==65536
 qpath=d/'qualified_writes.bin'
 count_expected=int(re.search(r'qualified_writes=(\d+)',summary)[1])
 last={};prev={};first_t=0;t_last=0;seq=0;win=[0,0,0];excl=0; boundary_seq=[0,0]
 # Detect gaps, reorder and timestamp regression before applying any data.
 with qpath.open('rb') as q:
  with mmap.mmap(q.fileno(),0,access=mmap.ACCESS_READ) as mm:
   assert len(mm)==rec.size*count_expected
   for s,t,pc,a,v in rec.iter_unpack(mm):
    assert s==seq+1 and t>=t_last and 0x4000<=a<0x6000
    if not seq:first_t=t
    seq=s;t_last=t
    win[0 if t<boundaries[0] else 1 if t<boundaries[1] else 2]+=1
    if t>=boundaries[0] and not boundary_seq[0]:boundary_seq[0]=s
    if t>=boundaries[1] and not boundary_seq[1]:boundary_seq[1]=s
    if 0x4672<=a<0x46b9:excl+=1;continue
    if a in last:prev[a]=last[a]
    last[a]=(s,t,pc,v)
   assert seq==count_expected
   # A real observed write that is materially required; deletion is tested against actual capture event.
   candidates=[(s,t,pc,a,v) for a,(s,t,pc,v) in last.items() if a in start and t>=start[a] and
          v!=(prev[a][3] if a in prev and prev[a][1]>=start[a] else sample[a]) and 1<s<seq]
   loss=min(candidates,key=lambda r:r[0])
   s,t,pc,a,v=loss
   # Stream prefix is already verified above. Physically remove its record from the
   # local consumer view (not source file), then check predecessor/next in that view.
   f0=rec.unpack_from(mm,(s-2)*rec.size)
   f1=rec.unpack_from(mm,s*rec.size)
   assert f0[0]+1!=f1[0] and f0[0]+2==f1[0]
   pred_after_drop=prev[a][3] if a in prev and prev[a][1]>=start[a] else sample[a]
   assert pred_after_drop!=mem[a]
   assert v==mem[a]
   seed={a:pred_after_drop};can=Consumer(s-2,seed)
   assert can.feed(f0)
   assert not can.feed(f1) and not can.live and not can.cells
   # Guard rejects a late copy of the removed event until a new qualified capture.
   missing=rec.unpack_from(mm,(s-1)*rec.size)
   assert not can.feed(missing) and not can.cells
   boundary_loss=[]
   for b in boundary_seq:
    b0=rec.unpack_from(mm,(b-2)*rec.size)
    b1=rec.unpack_from(mm,b*rec.size)
    c=Consumer(b-2,{a:mem[a]})
    assert c.feed(b0) and not c.feed(b1) and not c.cells
    boundary_loss.append({'dropped_seq':b,'valid_after_gap':len(c.cells)})
 # Update at end by latest qualified write since issue, else use validated serial seed.
 # When the latest write ties issue, write precedence is conservative.
 derived={}
 mismatch_naive=0;mismatch_exact=0;different_rule=0
 override=0;actual_after_read=0;after_delivery=0;same_tick=0
 with (d/'qualified_cells.csv').open('w') as f:
  w=csv.writer(f);w.writerow(['address','epoch','issue_cycle','sample_cycle_vm_oracle','receive_cycle','serial_seed','qualified_write_cycle','qualified_write_value','qualified_write_seq','value_at_final','origin','eligible_final_oracle'])
  for a in range(0x4000,0x6000):
   if a not in sample:
    w.writerow([f'{a:04x}','','','','','','','','','','UNKNOWN_EXCLUDED','']);continue
   st=start[a];ns=read_time[a];rx=receive[a];sv=sample[a]
   wr=last.get(a,(0,0,0,0));s,t,pc,v=wr
   if s and t>=st:
    vfinal=v;src='WRITE_SINCE_ISSUE';override+=1;after_delivery+=int(t>rx)
   else:
    vfinal=sv;src='SERIAL_SAMPLE'
   exact=v if s and t>=ns else sv
   actual_after_read+=int(s and t>ns);same_tick+=int(s and t==ns)
   different_rule+=vfinal!=exact
   mismatch_exact+=exact!=mem[a]
   mismatch_naive+=sv!=mem[a]
   derived[a]=vfinal
   w.writerow([f'{a:04x}',epochs[a],st,ns,rx,f'{sv:02x}',t if s else '',f'{v:02x}' if s else '',s if s else '',f'{vfinal:02x}',src,int(vfinal==mem[a])])
 assert len(derived)==8121 and all(mem[a]==v for a,v in derived.items())
 assert mismatch_exact==0 and different_rule==0 and excl>0 and all(k>0 for k in win)
 assert mismatch_naive in [189,193]
 # Modeled loss invalidates all from first missing source sequence; provenance gap makes
 # reusing any of those cache values as live incorrect even where final bytes happen to match.
 s,t,pc,a,v=loss
 report[rom]={'qualified_write_events':seq,'raw_write_sha256':filehash(qpath),'write_range_cycles':[first_t,t_last],
 'generation_boundaries':boundaries,'writes_by_generation':win,'writes_excluded_work_area':excl,
 'diagnostic_reads':8121,'final_eligible_match':8121,'final_unknown_excluded':71,'naive_snapshot_mismatches':mismatch_naive,
 'conservative_write_overrides':override,'latest_write_after_native_read':actual_after_read,'latest_write_after_response':after_delivery,
 'same_cycle_latest_write_and_sample':same_tick,
 'read_timestamp_oracle_mismatches':mismatch_exact,'oracle_vs_host_fallback_differences':different_rule,
 'loss_test':{'removed_source_seq':s,'removed_cycle':t,'removed_pc':f'{pc:04x}','address':f'{a:04x}',
  'silently_dropped_wrong_value':f'{pred_after_drop:02x}','expected':f'{mem[a]:02x}',
  'gap_expected':s,'gap_actual':s+1,'valid_after_gap':len(can.cells),'late_removed_rejected':not can.live},
 'boundary_loss_cases':boundary_loss,
 'main_loop_instructions':int(re.search(r'steps=(\d+)',summary)[1])}
print(json.dumps(report,indent=2))
