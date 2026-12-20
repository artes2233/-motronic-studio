"""Read-only descriptor/source verification, no VM or device."""
import hashlib,json,sys,zipfile
from pathlib import Path
from io import BytesIO
def sha(x):return hashlib.sha256(x).hexdigest()
EXPECTED='ab195f2dcbf7b1d0f010f148418a0cf30dd415943ef8db8d2ef56bda95e66683'
PROFILES={'B25':('stock25/b25/7951.bin','57302f5be00760fae50a1a4e033a19ba7206b0709201f44d5e21f086f4536822'),'B20':('stock25/b20/7951.bin','e211d46693c03002f74ff6abf4e817d5052e3d758e60141bd312881912644c44'),'CFAF':('temp_audit/7951.bin','7eba438b820cc14dc31d2b2c44b36c021353f3b859ebb3239bb928cafa862f35')}
def analyze(raw):
 if sha(raw)!=EXPECTED:raise ValueError('source SHA mismatch')
 z=zipfile.ZipFile(BytesIO(raw))
 if z.testzip() is not None: raise ValueError('CRC')
 result={'status':'VERIFIED_STATIC_ONLY','source_sha256':EXPECTED,'profiles':{},'archive_witnesses':{},'limits':['No native call to descriptor 82C2 proved','No physical units or writes','Literal pattern absence does not exclude computed/sequential caller']}
 for n,i in [('docs_ledger/v28/README.md',6),('docs_ledger/v28/ledger.csv',52),('docs_ledger/v28/axis_inputs.txt',93)]:
  content=z.read(n);line=content.splitlines()[i-1]
  result['archive_witnesses'][n]={'line':i,'member_sha256':sha(content),'line_sha256_without_newline':sha(line),'text':line.decode()}
 for profile,(name,pin) in PROFILES.items():
  b=z.read(name)
  if len(b)!=32768 or sha(b)!=pin:raise ValueError('ROM pin')
  def at(a,n=2):
   if not 0x8000<=a<=0x10000-n:raise ValueError('bounds')
   return b[a-0x8000:a-0x8000+n]
  def word(a):return int.from_bytes(at(a),'little')
  ds={}
  for a in range(0x8200,0x8300,2):
   w=word(a)
   if w&0x1ffe==0xba:ds[f'{a:04X}']={'word':f'{w:04X}','masked_offset':f'{w&0x1ffe:04X}','slot':f'{0xf8ce+(w&0x1ffe):04X}','slot_value':f'{word(0xf8ce+(w&0x1ffe)):04X}','literal_operand_patterns':[f'{i+0x8000:04X}' for i in range(len(b)-1) if b[i:i+2]==a.to_bytes(2,'little')]}
  if ds!={'829E':{'word':'20BA','masked_offset':'00BA','slot':'F988','slot_value':'F838','literal_operand_patterns':['B873']},'82C2':{'word':'00BA','masked_offset':'00BA','slot':'F988','slot_value':'F838','literal_operand_patterns':[]}}:raise ValueError('unexpected descriptors')
  result['profiles'][profile]={'member':name,'sha256':pin,'descriptor_scan_scope':'even CPU 8200..82FE','descriptors':ds,'header_F838':at(0xf838).hex(),'candidate_82C0_literal_at_D5B9_bytes':at(0xd5b8,13).hex(),'B872_bytes':at(0xb872,14).hex()}
 return result
if __name__=='__main__':
 raw=Path(sys.argv[1]).read_bytes();r=analyze(raw)
 for mutate in [raw[:-1],bytes([raw[0]^1])+raw[1:]]:
  try:analyze(mutate);raise AssertionError('bad archive accepted')
  except ValueError:pass
 r['negative_source_tests']=2
 print(json.dumps(r,indent=2,ensure_ascii=False))
