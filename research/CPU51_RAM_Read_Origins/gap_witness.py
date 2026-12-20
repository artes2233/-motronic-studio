"""Extract unmatched read endpoints with intervening events, not an atomic word."""
import csv,gzip,hashlib,io,json,pathlib,sys,zipfile,collections
from ram_origin import PIN,GZIP_SHA,require,sha
src=pathlib.Path(sys.argv[1]); out=pathlib.Path(sys.argv[2])
require(sha(src.read_bytes())==PIN,'archive SHA')
with zipfile.ZipFile(src) as z:g=z.read('native_full_export.jsonl.gz')
require(sha(g)==GZIP_SHA,'gzip SHA')
reads=list(csv.DictReader((out/'byte_read_origins.csv').open()))
pairs=list(csv.DictReader((out/'read_pair_witnesses.csv').open()))
used={int(p[k]) for p in pairs for k in ('low_read_seq','high_read_seq')}
missing=[r for r in reads if int(r['read_seq']) not in used]
require(len(missing)==2,'unmatched count')
a,b=missing;lo,hi=int(a['read_seq']),int(b['read_seq'])
require((lo,hi)==(95156,95187),'expected witness')
events=[]
with gzip.GzipFile(fileobj=io.BytesIO(g)) as f:
 for line in f:
    j=json.loads(line)
    if lo<=j['seq']<=hi:events.append(j)
    if j['seq']>hi:break
require(len(events)==32 and [j['seq'] for j in events]==list(range(lo,hi+1)),'sequence')
for j,r in zip((events[0],events[-1]),(a,b)):
 require((j['native_kind'],j['pc_hex'].upper(),int(j['address_hex'],16),j['cycles'],j['value_raw'])==('r',r['read_pc'],int(r['address'],16),int(r['read_tick']),int(r['read_raw'])),'endpoint')
mid=events[1:-1]
require(all(j['native_kind'] not in 'wr' for j in mid),'interposed RAM')
counts=collections.Counter(j['native_kind'] for j in mid)
require(counts=={'S':2,'B':2,'C':2,'R':24},'interposed kind counts')
s=dict(low_read_seq=lo,high_read_seq=hi,low_tick=int(a['read_tick']),high_tick=int(b['read_tick']),delta_ticks=int(b['read_tick'])-int(a['read_tick']),low_pc=a['read_pc'],high_pc=b['read_pc'],low_raw=int(a['read_raw']),high_raw=int(b['read_raw']),low_write_seq=int(a['last_write_seq']),high_write_seq=int(b['last_write_seq']),low_write_tick=int(a['last_write_tick']),high_write_tick=int(b['last_write_tick']),interposed_events=len(mid),interposed_kind_counts=dict(counts),interposed_observed_ram_writes=0,word_raw=None,atomicity='UNKNOWN',irq_cause='UNKNOWN',pairing='UNMATCHED_ENDPOINT_WITNESS_NOT_WORD')
require(s['delta_ticks']==1254 and s['low_write_seq']+1==s['high_write_seq'],'witness timing')
(out/'gap_witness.json').write_text(json.dumps(s,indent=2)+'\n')
with (out/'gap_events.csv').open('x',newline='') as f:
 keys=['seq','cycles','pc_hex','native_kind','address_hex','value_raw','source_member','source_member_sha256','source_line']
 w=csv.DictWriter(f,fieldnames=keys,extrasaction='ignore',lineterminator='\n');w.writeheader();w.writerows(events)
print(json.dumps(s,indent=2))
