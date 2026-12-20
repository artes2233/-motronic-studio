#!/usr/bin/env python3
"""Apply only to exact canonical KB43, on a new disposable copy. Do not run nested migrations."""
import pathlib,sys,hashlib,sqlite3,zipfile,shutil,json
parent=pathlib.Path(sys.argv[1]); inputs=pathlib.Path(sys.argv[2]); target=pathlib.Path(sys.argv[3])
W=pathlib.Path(__file__).parent
def fh(p):
 with p.open('rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()
H=lambda b:hashlib.sha256(b).hexdigest()
assert fh(parent)=='646a9283d222a941a5e7418b662115f0d928f1c5fdc558766acf8034dae11c1d'
assert not target.exists()
report=json.loads((W/'audit.json').read_text())
shutil.copyfile(parent,target)
c=sqlite3.connect(target);c.execute('PRAGMA foreign_keys=ON')
assert c.execute('PRAGMA integrity_check').fetchall()==[('ok',)]
assert c.execute('PRAGMA foreign_key_check').fetchall()==[]
tables=[r[0] for r in c.execute("select name from sqlite_master where type='table'")]
def counts():return {t:c.execute('SELECT count(*) FROM "'+t.replace('"','""')+'"').fetchone()[0] for t in tables}
before=counts();assert sum(before.values())==670305
srcs={
'fuel':('B86B/DE49','Fuel62: 624 archived board frames across 3 variants. B25 208 frames alias exact prior warm-phase capture, 14 member CSVs byte-identical; B20 and CFAF 416 observations total distinct variant profiles as reported, no new VM here. D9 consumer scope remains as in source.','VERIFIED_ARCHIVED_TRACE'),
'viewer':('228E/2297/2ECB','Evidence59: derived viewer; 32 fields in 4 original compact frames, 3 distinct payloads; no new observations. Do not merge run clocks.','VERIFIED_HOST'),
'phase':('E1CD/E3FC/DDEB','Phase-slot audit artifact accepted in rev21; preserve as evidence, never execute nested migration. No fresh VM or physical mapping.','VERIFIED_ARCHIVED_TRACE')}
added={}
c.execute('BEGIN IMMEDIATE')
for key,(pc,claim,status) in srcs.items():
 name,sha=report['inputs'][key];p=inputs/name;raw=p.read_bytes();assert H(raw)==sha
 assert not c.execute('select 1 from sources where name=? or sha256=?',(name,sha)).fetchone()
 z=zipfile.ZipFile(p); assert z.testzip() is None
 members=[n for n in z.namelist() if not n.endswith('/')];assert len(members)==len(set(members))
 existing={r[0] for r in c.execute('select distinct sha256 from kb15_members')}
 sid=c.execute('insert into sources(name,sha256,content) values(?,?,?)',(name,sha,raw)).lastrowid
 scope='Rev21 section 0Q accepted input; exact archive SHA/CRC checked. Archive evidence only; no new VM or physical claims. Member identities retained even if content digest matches another source.'
 c.execute('insert into kb15_provenance values(?,?,?)',(name,sha,scope))
 digests=set()
 for n in members:
  b=z.read(n);h=H(b);digests.add(h);c.execute('insert into kb15_members values(?,?,?,?)',(name,n,h,b))
 c.execute('insert into kb15_evidence values(?,?,?,?,?)',(name,sid,pc,claim,scope))
 c.execute('insert into findings(topic,description,status,source_id) values(?,?,?,?)',(name,claim,status,sid))
 added[key]={'source_id':sid,'sha':sha,'members':len(members),'distinct_members':len(digests),'incremental_distinct_members':len(digests-existing)}
name,sha=report['inputs']['compact']
src=c.execute('select id,content from sources where sha256=?',(sha,)).fetchall();assert len(src)==1 and H(src[0][1])==sha
claim='Rev21 P06 identity audit: compact frames 2/3 identical payload but distinct completion ticks separated by 81160 model ticks; 4 observations/3 unique payloads, R8E 4,5,5,0. 32 fields matched source reads, TX and completion. Fuel62 B20/B25/CFAF each 208 frames, distinct payloads 71/63/63; payload-only dedup loses 137/145/145. Exact B25 14-member replay alias, not independent new observations. Host fixture preserved 628 distinct historical observation IDs, treated 836 replay rows as existing, rejected 4 conflicting records; synthetic separate run equal payload/time accepted. No physical time or fresh VM.'
scope='VERIFIED_ARCHIVED_TRACE + VERIFIED_HOST fixture; see rev21 P06 audit.json and CSVs, sources pinned by SHA; no hardware or new CPU execution. Parent trace/test tables not expanded.'
c.execute('insert into kb15_evidence values(?,?,?,?,?)',(name,src[0][0],'P06_REV21_OBSERVATION_IDENTITY',claim,scope))
c.execute('insert into findings(topic,description,status,source_id) values(?,?,?,?)',('P06 rev21 observation identity and provenance',claim,'VERIFIED_ARCHIVED_TRACE',src[0][0]))
c.commit()
after=counts();delta={t:after[t]-before[t] for t in tables if after[t]!=before[t]}
assert delta=={'sources':3,'findings':4,'kb15_members':82,'kb15_provenance':3,'kb15_evidence':4},delta
assert c.execute('PRAGMA integrity_check').fetchall()==[('ok',)]
assert c.execute('PRAGMA foreign_key_check').fetchall()==[]
for t in ('test_results','kb33_trace_files','kb33_trace_rows'):assert before[t]==after[t]
# verify every newly inserted source/member by bytes; parent exact SHA checks ensure original input.
for key,d in added.items():
 name,sha=report['inputs'][key]
 assert H(c.execute('select content from sources where id=?',(d['source_id'],)).fetchone()[0])==sha
 rr=c.execute('select sha256,content from kb15_members where artifact=?',(name,)).fetchall()
 assert len(rr)==d['members'] and all(H(b)==h for h,b in rr)
c.close()
res={'parent_sha256':fh(parent),'candidate_sha256':fh(target),'before_rows':sum(before.values()),'after_rows':sum(after.values()),'delta':delta,'sources':added,'integrity':'ok','foreign_key_violations':0,'trace_test_counts_unchanged':True,'scope':'disposable tested copy, not master; no new VM; source and member checks limited to added rows'}
print(json.dumps(res,indent=2));(W/'migration_report.json').write_text(json.dumps(res,indent=2)+'\n')
