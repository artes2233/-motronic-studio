from pathlib import Path
import collections,csv,re,sys,json
p=Path(sys.argv[1] if len(sys.argv)>1 else Path(__file__).parent)
def rows(path):return list(csv.DictReader(path.open(),delimiter=';'))
report={}
for rom in ('b20','b25','cfaf'):
 d=p/rom
 frames=rows(d/'snapshot_read.csv')
 native=[r for r in rows(d/'native_read.csv') if 0x4000<=int(r['address'],16)<0x6000]
 life=rows(d/'lifecycle.csv')
 summary=(d/'summary.txt').read_text()
 assert all(x in summary for x in ('status=client_done','software_resets=0','wd=0','overruns=0','collisions=0','ROM_check=PASS')), summary
 assert len(native)==8121 and len(frames)==339
 periods={}
 members={}
 cur=0
 with (d/'observations.csv').open('w') as f:
  print('epoch;seq;address;value;native_read_cycle;host_receive_cycle;status',file=f)
  for fr in frames:
   epoch=int(fr['epoch'])
   by=[int(v,16) for v in fr['data_hex'].split()]
   assert len(by)==int(fr['length'],16)
   receive=int(fr['response_cycle'])
   base=int(fr['address'],16)
   seq=int(fr['seq'],16)
   periods.setdefault(epoch,[receive,receive,0,0])
   periods[epoch][1]=receive
   periods[epoch][2]+=1
   periods[epoch][3]+=len(by)
   assert seq==2*periods[epoch][2]+1<=255
   for i,v in enumerate(by):
    nr=native[cur];cur+=1
    sample=int(nr['cycle']);addr=int(nr['address'],16)
    assert sample<=receive and addr==base+i and int(nr['value'],16)==v
    assert addr not in members
    members[addr]=epoch
    print(f'{epoch};{seq:02x};{addr:04x};{v:02x};{sample};{receive};OBSERVED_NOT_LIVE',file=f)
  for a in range(0x4672,0x46b9):print(f';;{a:04x};;;;UNKNOWN_EXCLUDED',file=f)
 assert cur==8121 and set(members)==set(range(0x4000,0x4672))|set(range(0x46b9,0x6000))
 assert [z[2] for z in periods.values()]==[127,127,85]
 assert [r['pc'] for r in life if r['event']=='wake_accepted']==['3048']*3
 assert all(int(r['cd'],16)<int(r['threshold'],16)==50 for r in life if r['event']=='wake_accepted')
 assert [r['pc'] for r in life if r['event']=='closed']==['26b0']*2
 assert sum(r['event']=='old_generation_byte_dropped' for r in life)==56
 for r in life:
  if r['event']=='closed':
   before=int(r['cycle']);last=[int(b['data'],16) for b in rows(d/'client.csv') if b['event']=='TX' and int(b['cycle'])<before][-4:]
   assert last==[3,0,6,3],last  # 127 reads use request seq 02..FE; closing seq wraps to 00 (not used earlier)
 report[rom]={'epochs':periods,'observations':8121,'excluded':71,'stale_bytes_rejected':56,
              'instructions':int(re.search(r'steps=(\d+)',summary)[1])}
print(json.dumps(report,indent=2))
