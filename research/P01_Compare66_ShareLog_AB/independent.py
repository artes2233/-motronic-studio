import csv, pathlib, json, hashlib, io, collections, sys
p=pathlib.Path(sys.argv[1]); sha=lambda b:hashlib.sha256(b).hexdigest()
def read(n):
 b=(p/f'ARCHIVE_{n}.m405.json').read_bytes();d=json.loads(b);s=d['files']['trace.csv'];assert sha(s.encode())==d['manifest']['files']['trace.csv']['sha256'];return sha(b),sha(s.encode()),list(csv.DictReader(io.StringIO(s),delimiter=';'))
a,ah,ar=read('base')
for k in ('adc','rpm'):
 b,bh,br=read(k);aa={int(r['cycles']):(i,r) for i,r in enumerate(ar)};bb={int(r['cycles']):(i,r) for i,r in enumerate(br)};assert len(aa)==len(ar) and len(bb)==len(br)
 rows=list(csv.DictReader(open(f'{k}_44D8.csv'),delimiter=';'));assert len(rows)==len(aa.keys()|bb.keys());ct=collections.Counter()
 for r,t in zip(rows,sorted(aa.keys()|bb.keys())):
  assert int(r['relative_model_tick'])==t and r['capture_a_sha256']==a and r['capture_b_sha256']==b and r['trace_a_sha256']==ah and r['trace_b_sha256']==bh
  x=aa.get(t);y=bb.get(t);av=int(x[1]['44D8']) if x else None;bv=int(y[1]['44D8']) if y else None;st=('equal' if av==bv else 'changed') if x and y else 'only_a' if x else 'only_b';ct[st]+=1
  for col,val in [('a_index',x[0] if x else None),('b_index',y[0] if y else None),('a_raw',av),('b_raw',bv),('a_pc',x[1]['pc_hex'] if x else None),('b_pc',y[1]['pc_hex'] if y else None),('delta_b_minus_a',bv-av if x and y else None)]: assert r[col]==('' if val is None else str(val)),(col,t,r[col],val)
  assert r['status']==st and r['observation_kind']=='passive_snapshot'
 print(k, 'PASS',len(rows),dict(ct))
