#!/usr/bin/env python3
"""P06 rev21 0Q: independent evidence/observation identity audit; no VM execution."""
import sys, pathlib, zipfile, io, hashlib, csv, json, collections, sqlite3
D=pathlib.Path(sys.argv[1]); O=pathlib.Path(sys.argv[2]); O.mkdir(parents=True,exist_ok=True)
H=lambda b:hashlib.sha256(b).hexdigest()
names={
'fuel':('Motronic_405_Fuel62_D9_Native.zip','74b885076a2bcf0f13eff011dcc4a28294c5f8a625ca401c5644e7a61b04de93'),
'viewer':('Motronic_405_P01_Evidence59.zip','8a6c3194db7049bf0cc19f826d02dec1c6941bced85bf78729a57baf3c2a5c93'),
'phase':('Motronic_P06_KB43_Warm_Phase_Slot_Mask_Delta.zip','2b37e815824827802ad8efb8a630017a0e2f9d8f6c2581a77fc18a6283536d4b'),
'compact':('Motronic_405_Stock_Compact_Fast_Telemetry_VM.zip','9ba3ad9fa3ea5de220b260477ab1e5821a82cb5badd3405e2024499611941c3d'),
'parent':('Motronic_405_KB43_Reconciled.zip','1c9a35b10bd5d52c24c5ddeee7a09a908a4dd9a41578d0b8db40e96ae342b7de')}
z={}
for key,(n,h) in names.items():
 p=D/n
 assert hashlib.file_digest(p.open('rb'),'sha256').hexdigest()==h,n
 z[key]=zipfile.ZipFile(p)
 # The large parent is checked by exact digest; DB is independently checked by migrate.py.
 if key!='parent': assert z[key].testzip() is None,n
def rows(a,n,sep=','):return list(csv.DictReader(io.StringIO(a.read(n).decode()),delimiter=sep))
def dump(n,records):
 with (O/n).open('w',newline='',encoding='utf-8') as out:
  w=csv.DictWriter(out,fieldnames=list(records[0]));w.writeheader();w.writerows(records)
def identity(run,kind,tick,ordinal):
 # Explicit run provenance; equal bytes/timestamps alone never establish same execution.
 return H(json.dumps([run,kind,tick,ordinal],separators=(',',':')).encode())
def native_run(rom,source,run_path):
 return H(json.dumps([rom,source,run_path],separators=(',',':')).encode())
compact=z['compact']; viewer=z['viewer']; fuel=z['fuel']
native=rows(compact,'compact_fast_1745/compact/native.csv',';')
serial=rows(compact,'compact_fast_1745/compact/serial.csv',';')
read=[r for r in native if r['pc'] in ('228e','2ecb')]
tx=[r for r in serial if r['addr']=='7' and r['pc'] in ('2297','2ecb')]
done={r['cycle']:r for r in serial if r['addr']=='ff'}
fields=rows(viewer,'compact_fields.csv')
assert len(read)==len(tx)==len(fields)==32
compact_run=native_run('B25',names['compact'][1],'compact_fast_1745/compact')
frame_rows=[]; field_rows=[]
for j in range(4):
 fs=fields[8*j:8*j+8]; ticks=[int(r['read_tick']) for r in fs]
 assert len(set(ticks))==8 and ticks==sorted(ticks)
 end=int(fs[-1]['done_tick']); assert all(int(r['frame_done'])==end for r in fs)
 payload=bytes(int(r['raw']) for r in fs).hex()
 fid=identity(compact_run,'compact8',end,j+1)
 frame_rows.append(dict(observation_id=fid,run_id=compact_run,frame=j+1,complete_tick=end,payload_hex=payload,r8e=int(fs[2]['raw']),read_span=max(ticks)-min(ticks),min_age=min(end-t for t in ticks),max_age=max(end-t for t in ticks)))
 for i,r in enumerate(fs):
  n=read[j*8+i];t=tx[j*8+i]
  assert (int(n['cycle']),int(n['source'],16),int(n['value'],16))==(int(r['read_tick']),int(r['address'],16),int(r['raw']))
  assert (int(t['cycle']),int(t['value'],16))==(int(r['tx_tick']),int(r['raw']))
  assert int(done[r['done_tick']]['value'],16)==int(r['raw'])
  assert int(r['read_tick'])<=int(r['tx_tick'])<=int(r['done_tick'])<=end
  assert end-int(r['read_tick'])==int(r['age_at_frame_done'])
  field_rows.append(dict(observation_id=fid,field_index=i,address=r['address'],raw=r['raw'],read_tick=r['read_tick'],tx_tick=r['tx_tick'],done_tick=r['done_tick'],age_at_frame_done=r['age_at_frame_done'],native_pc=n['pc'],original_member='compact_fast_1745/compact/native.csv'))
assert frame_rows[1]['payload_hex']==frame_rows[2]['payload_hex']
assert frame_rows[1]['observation_id']!=frame_rows[2]['observation_id']
assert [r['r8e'] for r in frame_rows]==[4,5,5,0]
dump('compact_observations.csv',frame_rows);dump('compact_fields_provenance.csv',field_rows)
warm_bytes=z['parent'].read('next_inputs/Motronic_405_Warm_Phase_Native_VM.zip')
warm_sha=H(warm_bytes);assert warm_sha=='ac24cc45b1978ba0ffee7049751955e4a87291c671c1b22727fdf01292e74e19'
warm=zipfile.ZipFile(io.BytesIO(warm_bytes))
inputs=json.loads(fuel.read('inputs.json'))
matching=inputs['archive_B25_csv_matches'];assert len(matching)==14
aliases=[]
for n,h in matching.items():
 b=fuel.read('B25/'+n); w=warm.read('warm_phase_1800/result/'+n)
 assert b==w and H(b)==h
 aliases.append(dict(derived_member='B25/'+n,canonical_source_sha256=warm_sha,canonical_member='warm_phase_1800/result/'+n,member_sha256=h,relationship='EXACT_ARCHIVED_REPLAY'))
dump('b25_replay_aliases.csv',aliases)
# Canonical frame identities use prior warm source only for explicitly verified replay.
board=[]; run_summary={}
for v in ('B20','B25','CFAF'):
 member=v+'/exchange.csv'; rr=rows(fuel,member,';')
 assert len(rr)==208
 canonical_sha=warm_sha if v=='B25' else names['fuel'][1]
 run_path='warm_phase_1800/result' if v=='B25' else v
 rid=native_run(inputs['ROMs'][v],canonical_sha,run_path)
 assert all(int(a['ack_cycle'])<int(b['ack_cycle']) for a,b in zip(rr,rr[1:]))
 for i,r in enumerate(rr,1):
  board.append(dict(observation_id=identity(rid,'board_frame',int(r['ack_cycle']),i),run_id=rid,variant=v,ordinal=i,ack_tick=r['ack_cycle'],payload_hex=r['data_hex'],canonical_source_sha256=canonical_sha,canonical_run_path=run_path,origin_member=member,relationship='EXACT_ARCHIVED_REPLAY' if v=='B25' else 'REPORTED_NATIVE_DISTINCT_VARIANT'))
 distinct=len({r['data_hex'] for r in rr})
 run_summary[v]={'observations':len(rr),'distinct_payloads':distinct,'lost_by_payload_dedup':len(rr)-distinct,'origin':'existing replay' if v=='B25' else 'reported distinct variant'}
dump('board_observations.csv',board)
# Verify explicit alias merges only within same declared execution.
old=[]
for i,r in enumerate(rows(warm,'warm_phase_1800/result/exchange.csv',';'),1):
 rid=native_run(inputs['ROMs']['B25'],warm_sha,'warm_phase_1800/result')
 old.append(dict(observation_id=identity(rid,'board_frame',int(r['ack_cycle']),i),run_id=rid,variant='B25',ordinal=i,ack_tick=r['ack_cycle'],payload_hex=r['data_hex']))
assert [tuple(x[k] for k in old[0]) for x in old]==[tuple(x[k] for k in old[0]) for x in board if x['variant']=='B25']
# In-memory SQLite fixture tests ingestion policy; not the canonical KB schema.
c=sqlite3.connect(':memory:')
c.execute('CREATE TABLE observation(id TEXT PRIMARY KEY,run TEXT,tick INTEGER,ord INTEGER,payload TEXT)')
def ingest(rec,tick,ord):
 vals=(rec['observation_id'],rec['run_id'],int(rec[tick]),int(rec[ord]),rec['payload_hex'])
 prev=c.execute('SELECT * FROM observation WHERE id=?',(vals[0],)).fetchone()
 if prev is None:c.execute('INSERT INTO observation VALUES(?,?,?,?,?)',vals);return 'new'
 if prev==vals:return 'replay'
 raise ValueError('conflicting observation identity')
for r in frame_rows: assert ingest(r,'complete_tick','frame')=='new'
for r in reversed(frame_rows):assert ingest(r,'complete_tick','frame')=='replay'
for r in old:assert ingest(r,'ack_tick','ordinal')=='new'
assert collections.Counter(ingest(r,'ack_tick','ordinal') for r in board)=={'new':416,'replay':208}
assert c.execute('select count(*) from observation').fetchone()[0]==628
for r in reversed(board):assert ingest(r,'ack_tick','ordinal')=='replay'
# Each field of identity-associated record that changes must be rejected, not overwritten.
negative=0
for field,bad in [('payload_hex','ff'),('run_id','wrong'),('complete_tick',-1),('frame',999)]:
 r=dict(frame_rows[0]);r[field]=bad
 try:ingest(r,'complete_tick','frame')
 except ValueError:negative+=1
 else:raise AssertionError(field)
assert negative==4 and c.execute('select count(*) from observation').fetchone()[0]==628
# Equal timestamp/payload from explicitly different run must not collapse.
r=dict(frame_rows[0]);r['run_id']='synthetic-distinct-run';r['observation_id']=identity(r['run_id'],'compact8',r['complete_tick'],r['frame'])
assert ingest(r,'complete_tick','frame')=='new'
assert c.execute('select count(*) from observation').fetchone()[0]==629
report={'scope':'VERIFIED_ARCHIVED_TRACE and VERIFIED_HOST identity fixture; no new VM execution; no physical timing, causal D9 or cylinder mapping claims','inputs':names,'compact':{'frames':4,'distinct_payloads':3,'fields':32,'equal_frames':[2,3],'completion_tick_delta':frame_rows[2]['complete_tick']-frame_rows[1]['complete_tick'],'r8e':[4,5,5,0],'read_spans':[r['read_span'] for r in frame_rows],'max_ages':[r['max_age'] for r in frame_rows]},'board':run_summary,'board_total':624,'b25_replay_aliases':14,'board_incremental_vs_warm_b25':416,'compact_incremental_observations':0,'fixture':{'rows_from_4_compact_plus_624_board':628,'replay_rejected_as_new':4+208+624,'conflict_rejections':negative,'different_run_equal_payload_and_time_preserved':True,'synthetic_final_rows':629}}
(O/'audit.json').write_text(json.dumps(report,indent=2)+'\n')
print(json.dumps(report,indent=2))
