import csv,io,zipfile,hashlib,json,sqlite3,pathlib,sys,itertools,collections,shutil
P=pathlib.Path
H=lambda b:hashlib.sha256(b).hexdigest()
def FH(p):
 with open(p,'rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()
def rows(z,n,sep=','):return list(csv.DictReader(io.StringIO(z.read(n).decode()),delimiter=sep))
base=P(sys.argv[1]).resolve(); inputs=P(sys.argv[2]).resolve(); out=P(sys.argv[3]).resolve();out.mkdir(exist_ok=True)
parent='646a9283d222a941a5e7418b662115f0d928f1c5fdc558766acf8034dae11c1d'
assert FH(base)==parent
spec=[('Motronic_405_Fuel62_D9_Native.zip','74b885076a2bcf0f13eff011dcc4a28294c5f8a625ca401c5644e7a61b04de93','B86B/DE49','Archived native D9 observations: B25 reuses prior input tape and 14 exact CSVs, B20/CFAF distinct ROMs. One direct startup read per variant, not repeated downstream D9 proof.'),('Motronic_405_P01_Evidence59.zip','8a6c3194db7049bf0cc19f826d02dec1c6941bced85bf78729a57baf3c2a5c93','228E/2297/2ECB/2ED4','Derived host evidence from existing stock compact and private trim captures, no new VM stimulus. Four observations with three distinct payloads. Preserve capture identity plus frame ordinal, not payload or R8E.'),('Motronic_P06_KB43_Warm_Phase_Slot_Mask_Delta.zip','2b37e815824827802ad8efb8a630017a0e2f9d8f6c2581a77fc18a6283536d4b','E1CD/E3FC/DDEB','Derived phase-slot witness, 615 archived rows; not new native stimuli or physical cylinder assignment. Archive SQL is stored as evidence only, never executed by this migration.')]
C=sqlite3.connect(base.as_uri()+'?mode=ro',uri=True)
def original(name,sha):
 r=C.execute('select content from sources where name=? and sha256=?',(name,sha)).fetchone();assert r and H(r[0])==sha
 z=zipfile.ZipFile(io.BytesIO(r[0]));assert z.testzip() is None;return z
stocksha='9ba3ad9fa3ea5de220b260477ab1e5821a82cb5badd3405e2024499611941c3d'; warmsha='ac24cc45b1978ba0ffee7049751955e4a87291c671c1b22727fdf01292e74e19'
s=original('Motronic_405_Stock_Compact_Fast_Telemetry_VM.zip',stocksha);w=original('Motronic_405_Warm_Phase_Native_VM.zip',warmsha)
archives=[]
for name,sha,pc,claim in spec:
 p=inputs/name;assert FH(p)==sha;assert not C.execute('select 1 from sources where name=? or sha256=?',(name,sha)).fetchone();z=zipfile.ZipFile(p);assert z.testzip() is None; archives.append(z)
f,e,a=archives
meta=json.loads(f.read('inputs.json'));assert meta['KB43_sqlite']==parent and meta['warm_phase_zip']==warmsha
same=meta['archive_B25_csv_matches'];assert len(same)==14
for n,h in same.items():assert H(f.read('B25/'+n))==H(w.read('warm_phase_1800/result/'+n))==h
# Independent direct extraction, do not execute archive code.
prefix='compact_fast_1745/compact/'
ns=rows(s,prefix+'native.csv',';');ss=rows(s,prefix+'serial.csv',';'); native={int(r['cycle']):r for r in ns if r['pc'] in ('228e','2ecb')}; tx={int(r['cycle']):r for r in ss if r['addr']=='7'}; done={int(r['cycle']):r for r in ss if r['addr']=='ff'}
fields=rows(e,'compact_fields.csv');assert len(fields)==32
frames=[]
for i,g in itertools.groupby(fields,lambda r:int(r['frame'])):
 g=list(g);assert len(g)==8 and [int(r['index']) for r in g]==list(range(8));assert [int(r['address'],16) for r in g]==[0x4472,0x4473,0x8e,0xd4,0xd0,0xca,0xd2,0xb6]
 for r in g:
  rd,t,d,fd=(int(r[k]) for k in ('read_tick','tx_tick','done_tick','frame_done'));v=int(r['raw']);n=native[rd];assert int(n['source'],16)==int(r['address'],16) and int(n['value'],16)==v;assert int(tx[t]['value'],16)==int(done[d]['value'],16)==v;assert rd<=t<d<=fd and fd-rd==int(r['age_at_frame_done']);assert fd==int(g[-1]['done_tick'])
 capture=H((H(s.read(prefix+'native.csv'))+H(s.read(prefix+'serial.csv'))).encode());frames.append({'capture':capture,'ordinal':i,'payload':bytes(int(r['raw']) for r in g).hex(),'frame_done':int(g[-1]['done_tick']),'R8E':int(g[2]['raw'])})
assert len(frames)==4 and len({x['payload'] for x in frames})==3 and frames[1]['payload']==frames[2]['payload'] and frames[1]['frame_done']!=frames[2]['frame_done']
# Model an import policy, not a wire sequence detector. Exact same archived identity is idempotent; conflict must be rejected.
def import_samples(seq):
 store={}
 for r in seq:
  key=r['capture'],r['ordinal']
  if key in store and store[key]!=r:raise ValueError('identity conflict')
  store[key]=r
 return store
expected=import_samples(frames);permutations=0
for perm in itertools.permutations(frames):
 assert import_samples(list(perm)*2)==expected;permutations+=1
other=[dict(r,capture='synthetic-distinct-capture') for r in frames];assert len(import_samples(frames+other))==8
conflicts=0
for r in frames:
 for k,v in [('payload','0000000000000000'),('frame_done',r['frame_done']+1)]:
  try:import_samples(frames+[dict(r,**{k:v})])
  except ValueError:conflicts+=1
  else:raise AssertionError('conflict accepted')
assert conflicts==8
# New provenance counts: archive identity vs member bytes, not observation count.
existing={h for h, in C.execute('select distinct sha256 from kb15_members')};seen=set(existing);counts={}
for (name,sha,pc,claim),z in zip(spec,archives):
 names=[n for n in z.namelist() if not n.endswith('/')];assert len(names)==len(set(names));hs=[H(z.read(n)) for n in names];unique=set(hs);counts[name]={'members':len(hs),'distinct':len(unique),'already_in_parent':len(unique&existing),'incremental':len(unique-seen)};seen|=unique
assert len({r['capture'] for r in frames})==1
report={'task':'P06-0Q-provenance','status':'VERIFIED_HOST','parent':parent,'stock_source_sha':stocksha,'warm_source_sha':warmsha,'inputs':{x[0]:x[1] for x in spec},'B25_exact_csv':same,'fields_matched':len(fields),'frames':frames,'payload_distinct':3,'frame_observations':4,'synthetic_import_permutations_replayed':permutations,'synthetic_conflicts_rejected':conflicts,'synthetic_cross_capture_count':8,'archive_member_counts':counts,'new_unique_members':len(seen-existing),'new_VM_runs':0,'limits':'Synthetic import tests only. Capture identity derived from pinned archive trace hashes, not a physical wire ID; no claims on real packet loss, physical timing or units. No archive code executed.'}
(out/'evidence.json').write_text(json.dumps(report,indent=2)+'\n'); C.close()
# Build deterministic SQL delta via bound parameters; never execute nested migrations.
for j in (1,2):
 dest=out/f'temporary_{j}.sqlite';assert not dest.exists();shutil.copyfile(base,dest);c=sqlite3.connect(dest);c.execute('pragma foreign_keys=on');c.execute('begin immediate');before={t:c.execute(f'SELECT count(*) FROM "{t}"').fetchone()[0] for t, in c.execute("select name from sqlite_master where type='table'")}
 for (name,sha,pc,claim),z in zip(spec,archives):
  raw=(inputs/name).read_bytes();assert H(raw)==sha;scope='VERIFIED_HOST acceptance, archived native or host evidence as labeled; no new VM execution. Exact content verified; member identity does not imply new observation.'
  sid=c.execute('insert into sources(name,sha256,content) values(?,?,?)',(name,sha,raw)).lastrowid;c.execute('insert into kb15_provenance values(?,?,?)',(name,sha,scope))
  for n in z.namelist():
   if not n.endswith('/'):b=z.read(n);c.execute('insert into kb15_members values(?,?,?,?)',(name,n,H(b),b))
  c.execute('insert into kb15_evidence values(?,?,?,?,?)',(name,sid,pc,claim,scope));c.execute('insert into findings(topic,description,status,source_id) values(?,?,?,?)',(name+' '+pc,claim,'VERIFIED_HOST',sid))
 c.commit();assert c.execute('pragma integrity_check').fetchall()==[('ok',)];assert c.execute('pragma foreign_key_check').fetchall()==[]
 after={t:c.execute(f'SELECT count(*) FROM "{t}"').fetchone()[0] for t in before};assert all(after[t]==before[t] for t in before if t not in ('sources','kb15_provenance','kb15_members','kb15_evidence','findings'))
 hashes={}
 for t in ('sources','kb15_members'):
  hashes[t]=sum(1 for h,b in c.execute(f'SELECT sha256,content FROM {t}') if H(b)==h);assert hashes[t]==after[t]
 c.close(); report[f'replay_{j}']={'sha256':FH(dest),'row_delta':{t:after[t]-before[t] for t in before if after[t]!=before[t]},'integrity':'ok','fk':0,'hashed_blobs':hashes}
 dest.unlink()
assert report['replay_1']==report['replay_2'];assert FH(base)==parent
(out/'evidence.json').write_text(json.dumps(report,indent=2)+'\n');print(json.dumps(report,indent=2))
