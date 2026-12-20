import csv,io,json,hashlib,sqlite3,zipfile,pathlib,shutil,collections,subprocess,sys
P=pathlib.Path(sys.argv[1]); O=pathlib.Path(sys.argv[2]); O.mkdir(exist_ok=True,parents=True)
H=lambda b:hashlib.sha256(b).hexdigest()
def require(x,msg):
 if not x:raise RuntimeError(msg)
J=lambda x:json.dumps(x,ensure_ascii=False,separators=(',',':'))
def rows(z,n,d=','):return csv.DictReader(io.StringIO(z.read(n).decode('utf-8-sig')),delimiter=d)
def zipcheck(z):
 require(z.testzip() is None,'CRC'); counts=0
 for n in z.namelist():
  if n.endswith(('SHA256SUMS','MANIFEST.sha256')):
   for l in z.read(n).decode().splitlines():
    if not l.strip():continue
    h,f=l.split(maxsplit=1);f=f.lstrip('*');f=f.removeprefix('./');
    if f not in z.namelist():f=str(pathlib.PurePosixPath(n).parent/f)
    require(f in z.namelist() and H(z.read(f))==h, f'manifest {f}');counts+=1
 return counts
base=P/'Motronic_405_KB27_Reconciled.zip'; bz=zipfile.ZipFile(base); bc=zipcheck(bz)
bn='Motronic_405_KB27_Reconciled.sqlite'; b=bz.read(bn); require(H(b)==json.loads(bz.read('report.json'))['database_sha256'],'base digest')
db=O/'Motronic_405_KB28_Reconciled.sqlite';require(not db.exists(),'output already exists');db.write_bytes(b);c=sqlite3.connect(db);c.execute('pragma foreign_keys=on')
def integrity():
 require(c.execute('pragma integrity_check').fetchall()==[('ok',)],'integrity');require(not c.execute('pragma foreign_key_check').fetchall(),'FK')
def counts():return {n:c.execute('select count(*) from "'+n+'"').fetchone()[0] for n, in c.execute("select name from sqlite_master where type='table'")}
def hashes():
 a=0
 for s,h,blob in c.execute('select name,sha256,content from sources'):
  require(blob is not None and H(blob)==h,'source '+s);a+=1
 m=0
 for a1,n,h,blob in c.execute('select * from kb15_members'):
  require(H(blob)==h,'member '+n);m+=1
 return [a,m]
integrity();before=counts();basehash=hashes(); print('base',H(b),sum(before.values()),basehash,flush=True)
ROM={n:c.execute('select content from sources where id=?',(i,)).fetchone()[0] for n,i in [('b20',14),('b25',15),('cfaf',16)]};mask=c.execute('select content from sources where id=6').fetchone()[0]
refs={'b20':14,'b25':15,'cfaf':16}; expected_rom={'b20':'e211d46693c03002f74ff6abf4e817d5052e3d758e60141bd312881912644c44','b25':'57302f5be00760fae50a1a4e033a19ba7206b0709201f44d5e21f086f4536822','cfaf':'7eba438b820cc14dc31d2b2c44b36c021353f3b859ebb3239bb928cafa862f35'}
for n,r in ROM.items():require(H(r)==expected_rom[n],n)
require(H(mask)=='5923ed1baf97bf52dcd9b01f62e9414239412af846ad310ae63c539a473e61b8','mask')
report={'base_archive_sha256':H(base.read_bytes()),'base_sha256':H(b),'base_manifest_entries':bc,'base_blob_counts':basehash,'inputs':{},'checks':{},'limitations':['Original VM traces are archived upstream, not re-executed here.','Physical quantities, PCB timing and nonzero native 411A remain unverified.','Online39 is a host prototype, not RP2350 firmware; pre-numbering losses not detectable by sequence alone.']}
def imp(f,scope):
 z=zipfile.ZipFile(f);v=zipcheck(z); data=f.read_bytes();h=H(data);name=f.name
 require(not c.execute('select 1 from sources where name=? or sha256=?',(name,h)).fetchone(),'duplicate '+name)
 sid=c.execute('insert into sources(name,sha256,content) values(?,?,?)',(name,h,data)).lastrowid
 c.execute('insert into kb15_provenance values(?,?,?)',(name,h,scope))
 members=0
 for n in z.namelist():
  if n.endswith('/'):continue
  bb=z.read(n);c.execute('insert into kb15_members values(?,?,?,?)',(name,n,H(bb),bb));members+=1
 report['inputs'][name]={'sha256':h,'source_id':sid,'members':members,'manifest_entries_verified':v,'scope':scope}
 return z,sid,name
def add(sid,suite,data):c.execute('insert into test_results(source_id,suite,row_json) values(?,?,?)',(sid,suite,J(data)))
def ev(a,pc,claim,scope,source_ids=(14,15,16)):
 for i in source_ids:c.execute('insert into kb15_evidence values(?,?,?,?,?)',(a,i,pc,claim,scope))
def find(s):return next(P.glob(s))
# Verify the original byte sequences for the newly observed producer.
checks={'C584':'5b015d45491c','C5AC':'7f0166461e','C5B1':'641e1e','C5CC':'c3015a451c','E4DA':'c3015a4500','E4DF':'71f7c5','9637':'c301d64448','CFFC':'6701f0441c','D00D':'031c','D00F':'6701f0441c','D018':'c301f0441c','B86F':'39b609','B880':'c701d04649','DA4E':'b10802','DABB':'ac0346','DABE':'b04402'}
for n,r in ROM.items():
 for pc,bb in checks.items():a=int(pc,16)-0x8000;require(r[a:a+len(bytes.fromhex(bb))].hex()==bb,n+pc)
report['checks']['rom_exact_sequences']=len(checks)*3
# v35 all ADC rows independently evaluated from ROM.
z,sid,a=imp(find('*Audit_v35.zip'),'Archived original VM traces; independent ADC LUT value verification here; no physical voltage or sample time inference.')
for n,r in ROM.items():
 N=0;steps=0
 for x in rows(z,'docs_ledger/v35/'+n+'.csv'):
  d={k:int(v) if k!='kind' else v for k,v in x.items()};idx=d['adc0_latch']>>2; val=int.from_bytes(r[0x6bfc+2*idx:0x6bfe+2*idx],'little')
  require(d['ok']==1 and d['idx']==idx and d['adc0_latch']==d['adc0_expected'] and d['adc6_latch']==d['adc6_expected'] and val==d['raw_expected']==d['raw_observed'] and d['byte4640_observed']==d['byte4640_expected']==d['adc6_latch']>>2,'v35 '+n)
  add(sid,'KB28/v35/ADC/'+n,d);N+=1;steps+=d['steps']
 require(N==2188,'v35 count');report['checks']['v35_'+n]={'rows':N,'steps_archived':steps}
ledger=json.loads(z.read('docs_ledger/v35/ledger.json'));old={x[0]:x[1] for x in c.execute('select sha256,status from kb15_ledger')};require(set(old)=={x['sha256'] for x in ledger['records']},'ledger universe')
changes=[]
for x in ledger['records']:
 h=x['sha256'];s=x['status'];
 if old[h]!=s:
  require(old[h]=='INDEXED' and s=='PARTIAL','unexpected ledger transition');c.execute('update kb15_ledger set status=?,record_json=? where sha256=?',(s,J(x),h));changes.append(h)
report['ledger_changed']=changes;require(len(changes)==3,'ledger count')
ev(a,'DA4E..DAE4','ADC0 latch >>2 indexes LE16 LUT at EBFC; ADC6 latch >>2 is independently stored at 4640. 6564 archived rows checked against original ROM.','ROM_STATIC + ARCHIVED_VM_DATA_CHECKED; physical UNKNOWN')
# Independent bilinear oracle on F838 and integrator logged inputs.
z,sid,a=imp(find('*Idle_Upstream*.zip'),'Archived original VM results; independent ROM-derived interpolation and accumulator arithmetic checks. No physical actuator mapping.')
def axis(h,x):
 n=h[1];v=256-sum(h[2:2+n]);
 if x<=v:return 0,0,1
 for i,d in enumerate(h[2:n+1]):
  if x<v+d:return i,x-v,d
  v+=d
 return n-1,0,1
def lerp(a,b,ax):
 i,f,d=ax;v=(b-a)*f;return a+abs(v)//d*(1 if v>=0 else -1)
for n,r in ROM.items():
 t=r[0x7838:];y=t[10:];body=t[20:];require(t[1]==y[1]==8,'F838 dims');cnt=collections.Counter();steps=0
 for x in rows(z,n+'.csv',';'):
  k=x['kind'];v,w=int(x['input1']),int(x['input2']);actual=int(x['actual']);expected=int(x['expect']);
  if k=='add':ex=min(v+w,65535)
  elif k=='sub':ex=max(v-w,0) if w else 0
  elif x['b61']=='0':
   aa,bb=axis(t,v),axis(y,w)
   def row(i):return lerp(256*body[8*i+bb[0]],256*body[8*i+min(bb[0]+1,7)],bb)
   q=lerp(row(aa[0]),row(min(aa[0]+1,7)),aa);require(q==int(x['q8_actual'])==int(x['q8_expect']),'F838 Q8');ex=q>>8
  else:ex= v if cnt['map_bypass']%2 else r[0x6ad8];cnt['map_bypass']+=1
  require(actual==expected==ex,'idle '+n+str(x));cnt[k]+=1;steps+=int(x['steps'])
  add(sid,'KB28/idle/isolated/'+n,x)
 require(cnt['map']==66048 and cnt['add']==cnt['sub']==4420,'idle counts')
 native=0
 for x in rows(z,'native_'+n+'/idle_upstream.csv',';'):
  add(sid,'KB28/idle/native/'+n,x);native+=1
 report['checks']['idle_'+n]={'isolated':dict(cnt),'archived_steps':steps,'native_rows_imported':native}
ev(a,'CFFC..D018','44F0 saturating add/subtract; operand zero in subtract path clears accumulator (carry behavior); 44F1 high byte.','ROM_STATIC + ARCHIVED_VM_DATA_CHECKED; isolated artificial zero not proven native')
ev(a,'B86F..B880','B6.1 clear: F838 CD rows/D2 columns, 46D0 = high8(Q8.8). B6.1 set: EAD8 substitution.','ROM_STATIC + ARCHIVED_VM_DATA_CHECKED; no physical scale')
ev(a,'CFBD..CFDE','Native archived 46D1/6002 zero in tested scenario; 6005 only startup zero, indirect writers not excluded.','ARCHIVED_VM; board/physical UNKNOWN')
# Cross-check producer/consumer on exact archived native traces.
z,sid,a=imp(find('*Fuel_Additive*.zip'),'Archived original VM trace; independently recomputed producer and consume/reset using original BIN constants; no VM rerun.')
for mode in ('step','hold','invalid'):
 for n,r in ROM.items():
  name=mode+'-'+n;path='agent_additive_correction/final/'+name+'/additive.csv'; rr=[{k:(v if k in ('pc','exec','next') else int(v)) for k,v in x.items()} for x in rows(z,path,';')];at=lambda pc:[x for x in rr if x['pc']==x['exec']==pc];threshold=r[0x6a76];minimum=int.from_bytes(r[0x6a1a:0x6a1c],'little');vals=[]
  for p,q,s,e in zip(at('c5ba'),at('c5cc'),at('c5d1'),[x for x in at('e4bc') if x['455a']],strict=True):
   m=min(65535,2*p['4665']*p['4666']);d=p['4664'];v=min(65535,p['455a']+d*(m>>8));require(p['r1e']==m and d>threshold and p['r1c']&255==d and v==q['r1c']==s['455a']==e['455a'] and p['cycle']<q['cycle']<s['cycle']<e['cycle'],'455A chain'); vals.append({'cycle':e['cycle'],'contribution':v,'output':max(minimum,min(65535,e['r42']+v))})
  for e,v in zip([x for x in at('e4da') if x['455a']],vals,strict=True):require(e['44d8']==v['output'],'44D8 consume')
  for u,v,w in zip(at('e4da'),at('e4df'),at('e4e2'),strict=True):require(v['455a']==w['455a']==0 and not w['c5']&8,'reset')
  require(len(vals)==(4 if mode=='step' else 2),'count');require(len(at('c5d3'))==(117 if mode=='invalid' else 0),'invalid count');require(all(x['411a']==x['4116']==x['4118']==0 for x in rr if x['pc']==x['exec']),'411A natural');require(not at('c609'),'C609 reached')
  for x in rr:add(sid,'KB28/fuel/native/'+name,x)
  report['checks']['fuel_'+name]={'rows':len(rr),'consumed':vals,'invalid_dispatch':len(at('c5d3')),'reset_pairs':len(at('e4da'))}
ev(a,'C584..C5CC','Positive delta from two-sample lag; strict EA76 threshold, saturating coefficient and accumulator; step ADC2 produces two further native contributions per ROM.','ROM_STATIC + ARCHIVED_VM_DATA_CHECKED; physical enrichment units UNKNOWN')
ev(a,'E4BC..E4DF','Pending 455A consumed into 44D8 then cleared; C5.3 cleared.','ROM_STATIC + ARCHIVED_VM_DATA_CHECKED')
ev(a,'95CA..9637','Stock-designated AT and CFAF EA+F8.2 set: 44D6 zero; alternative config isolated path archived only.','ARCHIVED_VM + ROM_STATIC; normal nonzero 411A not reached')
ev(a,'C604..CCEE','C609 copy 44D6->411A bypass not reached; normal CCEE writes zero in sampled nine scenarios.','ARCHIVED_VM; unknown nonzero native 411A')
# Fresh executable host test.
z,sid,a=imp(find('*Online39*.zip'),'Host C++17 prototype independently compiled and executed; not production RP2350 or physical capture.')
src=O/'ring.cpp';src.write_bytes(z.read('coord53/ring.cpp'));exe=O/'ring_host';cmd=['g++','-O2','-std=c++17','-pthread','-Wall','-Wextra',str(src),'-o',str(exe)];subprocess.run(cmd,check=True);log=subprocess.check_output([str(exe)],text=True);(O/'online39_replay.log').write_text(log);require(log.strip()==z.read('coord53/test.log').decode().strip(),'host log differs');exe.unlink();add(sid,'KB28/Online39/HOST_REPLAY',{'command':cmd[:-3]+['ring.cpp','-o','ring_host'],'result':log.strip()});report['checks']['online39_fresh_host']=log.strip()
ev(a,'HOST_SPSC','Bounded queue, sticky overflow/unknown qualification, epoch/nonce, quiescent authoritative watermark; pre-numbering loss remains invisible.','HOST_REPLAY; RP2350 PHYSICAL_UNVERIFIED',(sid,))
# Preserve all previous tables and source hashes, no destructive edits except ledger progression.
c.commit();integrity();after=counts();require(set(before)==set(after),'schema changed');require(all(after[k]>=v for k,v in before.items()),'row deletion');report.update({'tables':len(after),'rows_before':sum(before.values()),'rows_after':sum(after.values()),'row_delta':{k:after[k]-v for k,v in before.items() if after[k]!=v},'source_member_hash_counts':hashes(),'integrity_check':'ok','foreign_key_check':[],'ledger_status':dict(c.execute('select status,count(*) from kb15_ledger group by status'))});c.close();report['db_sha256']=H(db.read_bytes());(O/'report.json').write_text(json.dumps(report,ensure_ascii=False,indent=2)+'\n');print(json.dumps({k:report[k] for k in ('rows_before','rows_after','row_delta','db_sha256','source_member_hash_counts','ledger_status')},indent=2),flush=True)
