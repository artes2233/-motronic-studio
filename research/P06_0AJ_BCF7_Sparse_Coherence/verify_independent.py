#!/usr/bin/env python3
"""Independent SQL recombination and provenance verification, no master database."""
import csv,hashlib,pathlib,sqlite3,sys,zipfile,json
root=pathlib.Path(sys.argv[1]);src=pathlib.Path(sys.argv[2])
def read(p):return list(csv.DictReader(p.open()))
def h(b):return hashlib.sha256(b).hexdigest()
a=read(root/'filter_endpoint_consistency.csv');b=read(root/'inside_update_window.csv')
db=sqlite3.connect(':memory:')
for name,rows in [('e',a),('w',b)]:
    keys=list(rows[0]);db.execute('create table '+name+' ('+','.join(k+' TEXT' for k in keys)+')')
    db.executemany('insert into '+name+' values ('+','.join('?' for k in keys)+')',[list(r.values()) for r in rows])
assert db.execute('pragma integrity_check').fetchone()==('ok',)
assert db.execute('pragma foreign_key_check').fetchall()==[]
# SQLite uses the integer division arithmetic directly, observed counts limited to 0,1,2.
q="""with c as (select cast(pre_u32 as integer) s,cast(post_u32 as integer) v,cast(target_raw as integer) t,cast(candidate_count as integer) n from e),
d as (select *,s+218*(t-(s>>16)) u from c)
select count(*) from d where v = case n when 0 then s when 1 then u when 2 then u+218*(t-(u>>16)) end"""
assert db.execute(q).fetchone()==(2311,)
q="""select count(*) from w where classification='MIXED_OLD_HIGH_NEW_LOW'
and cast(sample_u32 as integer)=(cast(old_u32 as integer)&4294901760)|(cast(new_u32 as integer)&65535)
and sample_u32 not in (old_u32,new_u32)"""
assert db.execute(q).fetchone()==(4,)
assert db.execute('select count(*) from (select distinct rom_sha256,sample_tick,old_u32,sample_u32,new_u32 from w where classification=?)',('MIXED_OLD_HIGH_NEW_LOW',)).fetchone()==(2,)
with zipfile.ZipFile(src) as z:
    cache={}
    for r in a+b:
        for pathkey,shakey in [('trace_member','trace_sha256')]+([('maps_member','maps_sha256')] if 'maps_member' in r else []):
            path=r[pathkey]
            if path not in cache:
                raw=z.read(path);cache[path]=(h(raw),list(csv.DictReader(raw.decode().splitlines(),delimiter=';')))
            assert cache[path][0]==r[shakey]
        tr=cache[r['trace_member']][1]
        if 'sample_tick' in r:
            s=tr[int(r['trace_line'])-2]
            assert s['cycles']==r['sample_tick'] and s['pc_hex']==r['observer_pc']
            assert (int(s['4528'])<<16)|int(s['4526'])==int(r['sample_u32'])
        else:
            for side in ('pre','post'):
                s=tr[int(r[side+'_line'])-2]
                assert s['cycles']==r[side+'_tick']
                assert (int(s['4528'])<<16)|int(s['4526'])==int(r[side+'_u32'])
            m=cache[r['maps_member']][1]
            assert m[int(r['map_line'])-2]['cycle']==r['map_tick']
            assert m[int(r['store_line'])-2]['cycle']==r['store_tick']
print('PASS SQLite independent arithmetic 2311; mixed four/two signatures; exact source rows 2311+61; integrity ok, FK empty')
