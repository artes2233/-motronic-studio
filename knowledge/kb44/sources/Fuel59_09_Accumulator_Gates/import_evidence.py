import hashlib, sqlite3, sys, zipfile, json
from pathlib import Path
if len(sys.argv) not in (3,4) or (len(sys.argv)==4 and sys.argv[3]!='--apply'):raise SystemExit('usage: import_evidence.py KB16.sqlite artifact.zip [--apply]')
p=Path(sys.argv[1]).resolve(); a=Path(sys.argv[2]).resolve(); apply=len(sys.argv)==4
assert a.name=='Motronic_Fuel59_09_Accumulator_Gates.zip'
src=sqlite3.connect(p.as_uri()+('' if apply else '?mode=ro'),uri=True)
assert src.execute('pragma integrity_check').fetchall()==[('ok',)];assert not src.execute('pragma foreign_key_check').fetchall()
c=src if apply else sqlite3.connect(':memory:')
if not apply:src.backup(c)
with zipfile.ZipFile(a) as z:
 manifest=json.loads(z.read('provenance.json')); sha=hashlib.sha256(a.read_bytes()).hexdigest()
 for n,h in manifest['evidence_member_sha256'].items():assert hashlib.sha256(z.read(n)).hexdigest()==h,n
 with c:
  prev=c.execute('select sha256 from kb15_provenance where artifact=?',(a.name,)).fetchone()
  if prev:assert prev==(sha,), 'conflicting archive already registered'
  c.execute('insert or ignore into kb15_provenance values (?,?,?)',(a.name,sha,'Fuel59_09 actual DOT09 machine tests, 1198656 PASS, physical UNKNOWN; not independent coordinator replay'))
  for n in z.namelist():
   b=z.read(n);h=hashlib.sha256(b).hexdigest();old=c.execute('select sha256 from kb15_members where artifact=? and member=?',(a.name,n)).fetchone();assert old is None or old==(h,)
   c.execute('insert or ignore into kb15_members values (?,?,?,?)',(a.name,n,h,b))
  for h in manifest['at_sha256']:
   ids=c.execute('select id,content from sources where sha256=?',(h,)).fetchall();assert len(ids)==1 and hashlib.sha256(ids[0][1]).hexdigest()==h
   sid=ids[0][0]
   for pc,claim in [('E518..E594','590112 PASS/image. B6.3 skip; B6.2 signed 6*R42; normal mask via 4004.6, RDA and byte[8176+R8E]; ordinary unmasked cap=min(65535,floor(240000000/4472)), zero cap FFFF in VM. Modulo32 accumulator, 9C.0 release gate and clear. Indices 0..7 tested.'),('E4BC/E4C9..E594','9216 PASS/image. Native EA1A=500. 44D8 stored before accumulation clamp, R42 unchanged; E513 clears 4648. B8.7=1 synthetic bypass, no external bus access.')]:
    scope='VM59 DOT09 candidate; user-stock-designated AT; synthetic isolated states; physical UNKNOWN'
    old=c.execute('select claim,scope from kb15_evidence where artifact=? and source_id=? and pc=?',(a.name,sid,pc)).fetchone();assert old is None or old==(claim,scope)
    c.execute('insert or ignore into kb15_evidence values (?,?,?,?,?)',(a.name,sid,pc,claim,scope))
  assert c.execute('pragma integrity_check').fetchall()==[('ok',)];assert not c.execute('pragma foreign_key_check').fetchall()
  print('archive',sha,'provenance rows',c.execute('select count(*) from kb15_provenance where artifact=?',(a.name,)).fetchone()[0],'evidence rows',c.execute('select count(*) from kb15_evidence where artifact=?',(a.name,)).fetchone()[0],'integrity OK; foreign keys OK;', 'APPLIED' if apply else 'IN-MEMORY DRY RUN ONLY')
