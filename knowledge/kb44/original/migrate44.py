import pathlib,hashlib,json,shutil,zipfile,io,sqlite3,sys,collections
W=pathlib.Path(__file__).parent
P=pathlib.Path(sys.argv[1]).resolve()
O=pathlib.Path(sys.argv[2]).resolve()
def H(b):return hashlib.sha256(b).hexdigest()
def FH(p):
 with p.open("rb") as f:return hashlib.file_digest(f,"sha256").hexdigest()
def J(x):return json.dumps(x,ensure_ascii=False,sort_keys=True,separators=(',',':'))
assert FH(P)=='646a9283d222a941a5e7418b662115f0d928f1c5fdc558766acf8034dae11c1d'
assert not O.exists()
rows=json.loads((W/'sources44.json').read_text())
shutil.copyfile(P,O)
c=sqlite3.connect(O.as_uri(),uri=True);c.execute('PRAGMA foreign_keys=on');c.execute('attach ? as parent',(P.as_uri()+'?mode=ro',));c.execute('begin immediate')
report={};ram_modified=[]
for f,sha,status,pc,claim in rows:
 name=pathlib.Path(f).name;raw=(W/'inputs44'/name).read_bytes();assert H(raw)==sha
 assert not c.execute('SELECT 1 FROM sources WHERE name=? OR sha256=?',(name,sha)).fetchone(),name
 if name.endswith('.zip'):
  z=zipfile.ZipFile(io.BytesIO(raw));assert z.testzip() is None
  names=[n for n in z.namelist() if not n.endswith('/')];assert len(names)==len(set(names));members={n:z.read(n) for n in names}
 else:
  assert name.endswith('.md')
  raw.decode('utf-8');names=[name];members={name:raw}
 scope='Exact source SHA and member content verified; classification distinguishes new native runs, derived archive replay, host fixtures and documentary evidence. No new VM runs during migration; physical claims excluded.'
 existing={h for h, in c.execute('SELECT DISTINCT sha256 FROM kb15_members')}
 new_hashes={H(b) for b in members.values()}-existing
 sid=c.execute('insert into sources(name,sha256,content) values(?,?,?)',(name,sha,raw)).lastrowid
 c.execute('insert into kb15_provenance values(?,?,?)',(name,sha,scope))
 for n,b in members.items():c.execute('insert into kb15_members values(?,?,?,?)',(name,n,H(b),b))
 c.execute('insert into kb15_evidence values(?,?,?,?,?)',(name,sid,pc,claim,scope))
 c.execute('insert into findings(topic,description,status,source_id) values(?,?,?,?)',(name+' '+pc,claim,status,sid))
 ledger_change=0
 report[name]={'sha256':sha,'members':len(members),'status':status,'ledger_changes':ledger_change,'source_id':sid,'distinct_member_hashes':len({H(b) for b in members.values()}),'new_hashes':len(new_hashes)}
c.commit()
assert c.execute('pragma main.integrity_check').fetchall()==[('ok',)]
assert not c.execute('pragma main.foreign_key_check').fetchall()
tables=[t for t, in c.execute("select name from parent.sqlite_master where type='table'")]
before={t:c.execute(f'SELECT count(*) FROM parent."{t}"').fetchone()[0] for t in tables}
after={t:c.execute(f'SELECT count(*) FROM main."{t}"').fetchone()[0] for t in tables}
for t in tables:
 cols='*'
 assert not c.execute(f'SELECT {cols} FROM parent."{t}" EXCEPT SELECT {cols} FROM main."{t}" LIMIT 1').fetchone(),t
for t in ('test_results','kb33_trace_files','kb33_trace_rows'):assert before[t]==after[t]
hashes={}
for t in ('sources','kb15_members'):
 hashes[t]=sum(1 for h,b in c.execute(f'SELECT sha256,content FROM main.{t}') if H(b)==h);assert hashes[t]==after[t]
assert sum(after.values())-sum(before.values())==sum(after[t]-before[t] for t in ('sources','findings','kb15_provenance','kb15_members','kb15_evidence'))
distinct={t:c.execute(f'SELECT count(DISTINCT sha256) FROM main.{t}').fetchone()[0] for t in ('sources','kb15_members')}
ledger_counts=dict(c.execute('SELECT status,count(*) FROM kb15_ledger GROUP BY status'))
c.close()
r={'parent_sha256':FH(P),'database_sha256':FH(O),'db_bytes':O.stat().st_size,'source_archives':report,'rows':sum(after.values()),'row_delta':{t:after[t]-before[t] for t in tables if after[t]!=before[t]},'hashed_blobs':hashes,'distinct_hashes':distinct,'ledger_counts':ledger_counts,'integrity':'ok','fk':0,'all_prior_rows_preserved':True,'ram_metadata_ids':sorted(ram_modified),'test_results_trace_rows_unchanged':True}
O.with_suffix('.report.json').write_text(json.dumps(r,indent=2)+'\n');print(J(r))
