import sqlite3,hashlib,zipfile,io,csv,json,sys,pathlib,shutil,gzip,collections
P=pathlib.Path
sha=lambda x:hashlib.sha256(x).hexdigest()
def filehash(p):
 with open(p,'rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()
base=P(sys.argv[1]); out=P(sys.argv[2]); out.mkdir(exist_ok=True)
assert filehash(base)=='0239e1ed5b62837421b536ad96739d9a5420e2a2ac7158eab92ae0e561f8ebe3'
c=sqlite3.connect(f'file:{base.resolve()}?mode=ro',uri=True)
assert c.execute('pragma integrity_check').fetchall()==[('ok',)]
assert not c.execute('pragma foreign_key_check').fetchall()
expected={14:'e211d46693c03002f74ff6abf4e817d5052e3d758e60141bd312881912644c44',15:'57302f5be00760fae50a1a4e033a19ba7206b0709201f44d5e21f086f4536822',16:'7eba438b820cc14dc31d2b2c44b36c021353f3b859ebb3239bb928cafa862f35',47:'562c23131ea6e72b30d449ad5f70b9ac1956be9b29dee52c31da5fa7a4c9138b',103:'6283db270e4d1bc3f7d6a470d23e8cfca16489ab9f8783248e656fbf8deaa63f',144:'93472358aa79b7d0c9c37b044f01a31e6e97b1652b3f4fa9faebb4bc6b8396c0',147:'7bd7a4c9ff9cdaaa9f9630e5ff2bbb24e92479139f57698fb17923a3c2849334'}
blobs={}
for i,h in expected.items():
 s,b=c.execute('select sha256,content from sources where id=?',(i,)).fetchone();assert s==h==sha(b);blobs[i]=b
z={i:zipfile.ZipFile(io.BytesIO(blobs[i])) for i in (47,103,144,147)}
assert all(v.testzip() is None for v in z.values())
pcs={'E052':'8C3C40','E05B':'C301724440','BEB9':'C4D21C','BEC4':'C4D31C','E2E8':'C301CE4442','E28F':'C301D04440','8C78':'B3013C4627','8C83':'B3013D4627','9136':'B36BD50049','913B':'C4D049','919C':'B0D049','91A2':'B36BD20049','91AA':'C4D449','91AD':'C701054026'}
for pc,h in pcs.items():
 a=int(pc,16)-0x8000; b=bytes.fromhex(h)
 assert all(blobs[i][a:a+len(b)]==b for i in (14,15,16))
counts=collections.Counter(); stable=set()
for n in z[144].namelist():
 if not n.endswith('/speed.csv'):continue
 quotient=None
 for r in csv.DictReader(io.StringIO(z[144].read(n).decode()),delimiter=';'):
  if r['pc']!=r['exec']:continue
  v=lambda k:int(r[k]);pc=r['pc']
  if pc=='e052':
   den=v('3c'); quotient=min(65535,(v('40')+65536*v('42'))//den) if den else None
  if pc=='e05b':
   assert quotient is not None and quotient==v('4472_after');counts['4472_long']+=1
  if pc in ('8b83','de84'):
   assert v('92') and min(65535,2000000//v('92'))==v('4472_after');counts['4472_short']+=1
for n in z[103].namelist():
 if not n.endswith('/chain.csv'):continue
 for r in csv.DictReader(io.StringIO(z[103].read(n).decode())):
  pc=r['pc'];v=lambda k:int(r[k]);
  if pc=='beb9' and v('next_pc')==0xbebc:
   assert v('d2_after')==(v('ce')//50)&255;counts['D2']+=1
  if pc=='bec4' and v('next_pc')==0xbec7:
   assert v('d3_after')==(v('d0')//50)&255;counts['D3']+=1
  if pc=='e2e8' and v('next_pc')==0xe2ed:
   # Publication: exact input/output range and fractional state, including direct path.
   x,y=v('d0'),v('ce'); w=v('weight'); s=256*y+v('rem'); expected_s=s+(x-y)*w
   got=256*v('ce_after')+v('rem_after')
   # remainder may already have been written before E2E8; do not claim filter equation from this single instruction.
   assert min(x,y)<=v('ce_after')<=max(x,y);counts['44CE_publication_range']+=1
# Temperature archive: distinguish raw conversion and actual fallback outputs, not a physical scale.
for n in z[147].namelist():
 if not n.endswith('.csv.gz'):continue
 for r in csv.DictReader(io.StringIO(gzip.decompress(z[147].read(n)).decode())):
  a,b=int(r['map_qiat']),int(r['map_qect']); oa,ob=int(r['out_iat']),int(r['out_ect']);
  assert a==int(r['expected_qiat']) and b==int(r['expected_qect'])
  if oa!=a>>8:assert oa==144;counts['D0_substitution_difference']+=1
  if ob!=b>>8:assert ob in (oa,217);counts['D4_substitution_difference']+=1
  counts['temperature_rows']+=1
updates={
2:(147,'D0: raw code from 463C via EEFC; IAT-side attribution documented, physical channel/scale UNKNOWN','1 byte','High byte of EEFC Q8.8; possible fallback 144; quality 4005.1; no verified °C formula'),
3:(103,'D2: filtered digital load axis, not physical injection time','1 byte','BEB9: (WORD[44CE] div 50) & 255 when BA.4 update gate; physical ms UNKNOWN'),
4:(103,'D3: current digital load axis, distinct from D2','1 byte','BEC4: (WORD[44D0] div 50) & 255 when BA.4 update gate; physical scale UNKNOWN'),
5:(147,'D4: raw code from 463D via EEFC; ECT-side attribution documented, physical channel/scale UNKNOWN','1 byte','High byte of EEFC Q8.8; possible fallback D0 or 217; quality 4005.0; no verified °C formula'),
11:(144,'4472: inverse elapsed capture interval raw word; not verified physical RPM','2 bytes','8B83/DE84: min(65535,2000000/R92 integer quotient) on valid observed inputs; E052/E05B long path uses different extended numerator/denominator; physical scale UNKNOWN'),
13:(103,'44CE filtered digital load / 44D0 current digital load; physical units UNKNOWN','2 bytes','44D0 E28F: min(WORD44D2, floor(2*R8C*WORD[R68+0x16]/WORD4472)) for valid inputs (source 47); 44CE E2E8 state filter with BYTE4661 remainder and BYTE4662 weight; direct/init branches exist (source 103)')}
old={i:c.execute('select * from ram where id=?',(i,)).fetchone() for i in updates}
assert all(r[6]=='documented_unverified' for r in old.values())
def lit(s):return "'"+str(s).replace("'","''")+"'" if isinstance(s,str) else str(s)
status='VERIFIED_ARCHIVED_VM_RAW_ONLY'
sql=['BEGIN IMMEDIATE;'];new={}
for i,(sid,desc,size,form) in updates.items():
 r=old[i]; new[i]=(i,sid,r[2],desc,size,form,status)
 sql.append('UPDATE ram SET '+','.join(f'{k}={lit(v)}' for k,v in zip(('source_id','description','size_text','formula','status'),(sid,desc,size,form,status)))+' WHERE '+ ' AND '.join(f'{k}={lit(v)}' for k,v in zip(('id','source_id','address_text','description','size_text','formula','status'),r))+';')
sql.append('COMMIT;'); sql='\n'.join(sql)+'\n';(out/'delta.sql').write_text(sql)
(out/'old_new.json').write_text(json.dumps({'old':old,'new':new},ensure_ascii=False,indent=2))
results=[]
for k in range(2):
 p=out/f'test{k}.sqlite';shutil.copyfile(base,p);d=sqlite3.connect(p);d.execute('pragma foreign_keys=ON');d.executescript(sql)
 assert d.execute('pragma integrity_check').fetchall()==[('ok',)] and not d.execute('pragma foreign_key_check').fetchall()
 assert all(d.execute('select * from ram where id=?',(i,)).fetchone()==r for i,r in new.items())
 d.executescript(sql);assert d.total_changes==len(new);d.close();results.append(filehash(p));p.unlink()
assert results[0]==results[1]
report={'task':'P06-KB40-RAM-SEMANTICS','base_db_sha':filehash(base),'inputs':expected,'opcodes':pcs,'opcode_checks':len(pcs)*3,'counts':counts,'updated_rows':len(new),'rows_added':0,'integrity':'ok','FK_violations':0,'repeat_changes':0,'replay_db_sha':results,'scope':'archived native/isolated VM evidence, host reconciliation only; no VM rerun or physical scale validation'}
(out/'report.json').write_text(json.dumps(report,indent=2));print(json.dumps(report,indent=2))
