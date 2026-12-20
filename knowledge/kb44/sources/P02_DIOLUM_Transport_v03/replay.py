import csv,zipfile,hashlib,sys, pathlib, decimal, struct
from decimal import Decimal as D
p=pathlib.Path(__file__).parent
sha=lambda b:hashlib.sha256(b).hexdigest()
rows=list(csv.DictReader((p/'disassembly.csv').open()))
# Matrix table offsets and rows verified against original container's table header.
with zipfile.ZipFile(sys.argv[1]) as z, (p/'matrix.csv').open('w') as f:
 w=csv.writer(f);w.writerow(['variant','offset','name','source','address','order','type','a','b','unit'])
 for name in ['DME31.prg','DME31_R.prg']:
  b=z.read(name);d=b[:160]+bytes(x^247 for x in b[160:]);t=struct.unpack_from('<I',b,0x84)[0]+4
  assert d[t:t+64].split(b'\0')[0]==b'BETRIEBSWMATRIX';a,_,cols,n=struct.unpack_from('<4I',d,t+64); assert cols==8
  cur=a;cells=[]
  for i in range((n+1)*cols):
   e=d.index(0,cur);cells.append((cur,d[cur:e].decode('cp1252')));cur=e+1
  assert [v for _,v in cells[:8]]==['NAME','QUELLE','ZELLE','ORD','TYP','FAKT_A','FAKT_B','EINH']
  for i in range(8,len(cells),8):w.writerow([name,hex(cells[i][0]),*[v for _,v in cells[i:i+8]]])
  print(name,n,'matrix rows verified')
# Inspect actual ADC0 and relevant status branches; PRG has same three allowed IDs, not command-specific.
for job,pc in [('STATUS_LMM_VOLT',0x5904),('STATUS_MOTORDREHZAHL',0x67e1),('STATUS_LAST',0x6ba7)]:
 rr=[r for r in rows if r['variant']=='DME31.prg' and r['job']==job];i=next(i for i,r in enumerate(rr) if int(r['offset'],16)==pc)
 assert rr[i]['mnemonic']=='xsend'; checks=rr[i+1:i+7:2];assert [(r['opcode'],r['arg0_hex'],r['arg1_hex']) for r in checks]==[('02','1e 02 00',v) for v in ('fb','fd','fe')]
 assert len({r['branch_target'] for r in rr[i+2:i+7:2]})==1
 print(job,hex(pc),'reply ID common allowlist FB FD FE verified')
# Archived VM responses, no new native execution. Apply only PRG ADC0 linear path to actual data.
assert sha(pathlib.Path(sys.argv[2]).read_bytes())=='ab76b2d5706f8f84909044fb8c38a8883bea74eb680037a8d6ef0b2931b7f6de'
with zipfile.ZipFile(sys.argv[2]) as z,(p/'adc0_replay.csv').open('w') as f:
 w=csv.writer(f);w.writerow(['trace','cycle','epoch','seq','payload','raw_be16','diolum_display_V','swapped_counterexample_V']);n=0;values=set()
 for name in z.namelist():
  if not name.endswith('/snapshot_read.csv'):continue
  for r in csv.DictReader(z.read(name).decode().splitlines(),delimiter=';'):
   if r['command']!='8':continue
   assert (r['reply'],r['address'],r['parameter'])==('fb','0','0');data=bytes(int(x,16) for x in r['data_hex'].split());assert len(data)==2;raw=int.from_bytes(data,'big');assert raw<=1023;values.add(raw);n+=1
   w.writerow([name,r['response_cycle'],r['epoch'],r['seq'],data.hex(),raw,D(raw)*D('0.003175')+D('1.899'),D(int.from_bytes(data,'little'))*D('0.003175')+D('1.899')])
 print('archive ADC0 samples',n,'distinct raw',sorted(values));assert n==24
