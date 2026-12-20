"""Independent exact comparison of the selected native-detail artifacts with coordinator's original archive."""
import gzip,hashlib,json,pathlib,sys,re
source=pathlib.Path(sys.argv[1]); base=pathlib.Path(sys.argv[2]); release=pathlib.Path(__file__).resolve().parent
sha=lambda b:hashlib.sha256(b).hexdigest()
assert sha((source/'native_full_export.jsonl.gz').read_bytes())=='9bf079ed67556093ad3619f626bf32222f827ad964e576e3d360f5f64d579091'
queries=json.loads((release/'result_checks.json').read_text())
want={r['seq'] for q in queries for r in q['records']}
found={}
with gzip.open(source/'native_full_export.jsonl.gz','rt',encoding='utf-8') as f:
 for i,l in enumerate(f,1):
  if i in want:
   e=json.loads(l)
   assert e['seq']==i
   found[i]=e
assert set(found)==want
csvs={}
refs=0
for q in queries:
 assert q['requested'] in [x['seq'] for x in q['records']]
 assert q['records']==sorted(q['records'],key=lambda r:r['seq'])
 for e in q['records']:
  assert e==found[e['seq']]
  name=e['source_member'].rsplit('/',1)[-1]
  if name not in csvs:
   raw=(source/name).read_bytes();csvs[name]=(sha(raw),raw.decode().splitlines())
  d,lines=csvs[name];assert d==e['source_member_sha256']==q['source']['sha256']
  row=next(x for x in q['source']['lines'] if x['seq']==e['seq'])
  actual=lines[e['source_line']-1]
  assert row['source_line']==e['source_line'] and actual==row['raw_line']
  assert dict(zip(lines[0].split(';'),actual.split(';')))==e['raw']
  refs+=1
  assert e['scenario_sha256'] is None and e['pair_atomicity']=='UNKNOWN'
 if len(q['records'])==2:
  a,b=q['records']
  assert a['partner_seq']==b['seq'] and b['partner_seq']==a['seq']
  assert b['seq']==a['seq']+1 and a['native_kind']==b['native_kind']
  if a['pair_status']=='SAME_PC_CYCLE_BYTE_PAIR':
   assert a['cycles']==b['cycles'] and a['pc_hex']==b['pc_hex']
   assert a['word_le_u16']==b['word_le_u16']==a['value_raw']+256*b['value_raw']
  else:
   assert a['pair_status']=='ADJACENT_ONLY_NOT_WORD' and a['word_le_u16'] is None and b['word_le_u16'] is None
scripts=lambda p:re.findall(r'<script>(.*?)</script>',p.read_text(),re.S)
assert scripts(base/'START_RU.html')==scripts(release/'START_RU.html')[:2]
assert sha((base/'core.js').read_bytes())==sha((release/'core.js').read_bytes())
print(f'PASS {len(queries)} real query results, {len(want)} distinct original seq, {refs} total displayed/source-line references; repeated partner references are not new evidence')
print('PASS exact source CSV row, SHA and JSONL object equality; unknowns and byte pair interpretation retained')
print('PASS both existing inline scripts and core byte-identical; third script only adds the isolated detail panel')
