"""Extract only matching originals from a local canonical KB40, never edit DB."""
import hashlib, sqlite3, pathlib, sys, csv
sha=lambda b:hashlib.sha256(b).hexdigest()
assert len(sys.argv)==2, 'Usage: python extract_inputs.py path-to-KB40.sqlite'
p=pathlib.Path(sys.argv[1]).resolve(); h=hashlib.file_digest(p.open('rb'),'sha256').hexdigest(); assert h=='0239e1ed5b62837421b536ad96739d9a5420e2a2ac7158eab92ae0e561f8ebe3'
c=sqlite3.connect(p.as_uri()+'?mode=ro',uri=True); assert c.execute('pragma integrity_check').fetchall()==[('ok',)]; assert not c.execute('pragma foreign_key_check').fetchone(); print('DB integrity OK/FK0',h)
root=pathlib.Path('rom_inputs'); root.mkdir(exist_ok=True)
roms={}
for name,expected,base in [('mask','5923ed1baf97bf52dcd9b01f62e9414239412af846ad310ae63c539a473e61b8',0x2000),('B20','e211d46693c03002f74ff6abf4e817d5052e3d758e60141bd312881912644c44',0x8000),('B25','57302f5be00760fae50a1a4e033a19ba7206b0709201f44d5e21f086f4536822',0x8000),('CFAF','7eba438b820cc14dc31d2b2c44b36c021353f3b859ebb3239bb928cafa862f35',0x8000)]:
 b=c.execute('select content from sources where sha256=?',(expected,)).fetchone()[0]; assert sha(b)==expected; (root/(name+'.bin')).write_bytes(b); roms[name]=(base,b); print(name,len(b),expected)
spans=[(0x2773,0x2779),(0x3437,0x343a),(0x3833,0x3836),(0x8652,0x8652),(0x9015,0x9018),(0xa64d,0xa650),(0xa668,0xa66b),(0xac91,0xac94),(0xad14,0xad17),(0xb3cf,0xb3d5),(0xb4b9,0xb4bf),(0xb522,0xb528),(0xb569,0xb56f),(0x3208,0x3273),(0x8eef,0x8f91)]
with open('pc_bytes.csv','w',newline='') as f:
 w=csv.writer(f); w.writerow(['rom','pc','actual_bytes','KB_assembly','matches_KB_bytes'])
 for start,end in spans:
  for pc,bs,asm in c.execute('select address,bytes,assembly from instructions where address between ? and ? order by address',(start,end)):
   for n,(base,b) in roms.items():
    if base<=pc<base+len(b):
     actual=b[pc-base:pc-base+len(bs)];w.writerow([n,f'{pc:04X}',actual.hex(),asm,int(actual==bs)]); assert actual==bs,(n,hex(pc))
print('All selected original instruction byte comparisons PASS')
