from pathlib import Path
import json,csv,collections,hashlib,zipfile,ctypes as C,copy
p=Path(__file__).resolve().parent
base=p.parent.parent
old=json.loads((p.parent/'v49/ledger.json').read_text())
d=copy.deepcopy(old)
claims={
'3325d5c6':'MS40 only: 00D5[R84]→01D5 conditional RW84=0100; two byte-pair slots, 01D4 index; B079 R68 exception. No physical 405 meaning.',
'43dde08b':'Mixed historic toolbox reports; 301/301 applies to available base+ODA, not new VM executions. 7951 BE799C checksum differs from historical 7980 formula; modified 402/403 .cpt not stock 405 command.',
'32706d0d':'Bundle targets SW1267356548 not 7951; mask sum5089; 7951 68C0=0A0445 vs 6548 B10711; same separate external UART routine relocated +0xE3 to 6998..69FD; normal TX evidence SP_CON11 is distinct. 9375 conditional BH12 MHz only. No stock live tuning.',
'b3c542dd':'Architecture decoder/editor layers, legacy CORE_OBJS description contradicted by source Makefile cfg.o optab.o decode96; no timing evidence.',
'54fb4ee5':'Initial Z80/6502 scope historic; archived MCS96 CFG source and golden exist, indirect edge unresolved; no execution.',
'1b838427':'Repository guidance read as data; Makefile contradicts bare dasm96 link description. No instructions from document followed.',
'b0a011bb':'Comparison survey only; no ECU evidence.',
'ae1dad52':'README split ROM/MCS96 CFG claims corroborated by source/test inventory only, not run.',
'7ea0c23f':'Usage split ROM f@ and c/p/v roots; indirect indeterminate; binary offsets differ from CPU addresses.',
'65fba7de':'19 utilities, 142 Z80 and 175 STM8 cases described, not new MCS96 execution. Separate MCS96 golden inventory.',
'339e901d':'PM0044 STM8 reference and 175 variants, not MCS96.',
'3d77012f':'STM8 generated snapshot/YAML intent, no CPU timing evidence.',
'5ae19a2a':'Z80 generated 142-case snapshot not MCS96.',
'18dbc21b':'19-case framework does not prove aggregate/dasm96 execution; source evidence only.'
}
# Read exact RAR members, independently verify full digests.
exec((p.parent/'v49/extract.py').read_text().split('wanted=')[0])
rows=[r for r in d['records'] if r['status']=='INDEXED']; assert len(rows)==14
want={r['sources'][0]['path'] for r in rows if r['sources'][0]['archive']=='rp_adapter.rar'}
found={}
h=new();filt(h);fmt(h);assert op(h,str(base/'rp_adapter.rar').encode(),65536)==0
while True:
 e=P(); status=nxt(h,C.byref(e))
 if status==1:break
 if status< -20:raise RuntimeError(status)
 n=name(e).decode('utf8','replace')
 if n not in want:continue
 b=C.create_string_buffer(65536);chunks=[]
 while True:
  count=data(h,b,len(b))
  if count==0:break
  if count<0:raise RuntimeError(count)
  chunks.append(b.raw[:count])
 found[n]=b''.join(chunks)
free(h)
assert set(found)==want
for r in rows:
 src=r['sources'][0]; arc=src['archive']; member=src['path']
 if arc=='rp_adapter.rar': v=found[member]
 else:
  f=base/('docs_last/dasmxx-master.zip' if arc=='dasmxx-master.zip' else arc)
  with zipfile.ZipFile(f) as z:v=z.read(member)
 assert (len(v),len(v.splitlines()),hashlib.sha256(v).hexdigest())==(r['size'],r['lines'],r['sha256'])
 k=r['sha256'][:8]; (p/(k+'.md')).write_bytes(v)
 r.update(status='PARTIAL',verified_claims=[claims[k]],unresolved=['Full read is not full claim validation. No new VM or physical measurements.'])
d['new_full_read_in_v50']=14
d['status_counts']=dict(collections.Counter(r['status'] for r in d['records']))
assert d['status_counts']=={'PARTIAL':161,'READ':3} and sum(r['lines'] for r in d['records'])==30224
assert sum(a==b for a,b in zip(old['records'],d['records']))==150
(p/'ledger.json').write_text(json.dumps(d,ensure_ascii=False,indent=2))
with (p/'ledger.csv').open('w',newline='',encoding='utf-8-sig') as f:
 w=csv.writer(f);w.writerow(['sha256','size','lines','status','sources','verified_claims','unresolved','read_summary'])
 for r in d['records']:w.writerow([r['sha256'],r['size'],r['lines'],r['status'],' | '.join(x['archive']+': '+x['path'] for x in r['sources']),' | '.join(r['verified_claims']),' | '.join(r['unresolved']),r.get('read_summary','')])
print('PASS 164/164 original unique docs; lines 30224; 150 prior records unchanged; 14 transitioned INDEXED→PARTIAL')
