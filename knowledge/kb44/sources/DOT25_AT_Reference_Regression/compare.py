from pathlib import Path
import hashlib,struct,csv,collections
root=Path(__file__).resolve().parent.parent
cf=(root/'temp_audit/7951.bin').read_bytes()
p20=root/'stock25/b20/7951.bin';p25=root/'stock25/b25/7951.bin'
t20=next((root/'stock_received').glob('405 M50B20*'));t25=next((root/'stock_received').glob('m50b25*'))
def report(name,a,b):
 changed=[(i+0x8000,x,y) for i,(x,y) in enumerate(zip(a,b)) if x!=y]
 print(name,'total',len(changed),'code',sum(p<0xea00 for p,*_ in changed))
 with (root/'stock25'/f'{name}.csv').open('w',newline='') as f:
  w=csv.writer(f);w.writerow(['PC','A','B']);w.writerows((f'{i:04X}',f'{x:02X}',f'{y:02X}') for i,x,y in changed)
 seg=collections.Counter('cal EA00-F996' if p<0xf997 else 'metadata/spare F997-FFFF' for p,*_ in changed)
 print(seg)
 if len(changed)<100: print(' '.join(f'{i:04X}:{x:02X}>{y:02X}' for i,x,y in changed))
for n,p in [('AT_B20',p20),('AT_B25',p25)]:
 b=p.read_bytes();print(n,hashlib.sha256(b).hexdigest(),hashlib.md5(b).hexdigest(), 'EAF8/9',b[0x6af8:0x6afa].hex(),'EAD2/D3',b[0x6ad2:0x6ad4].hex(),'D7',b[0x6ad7])
 print('cal',struct.unpack('<3H',b[0x6a16:0x6a1c]),'mask+code stored LE',struct.unpack('<2H',b[0x7ffa:0x7ffe]),'code sum',sum(b[:0x6a00])&65535)
 report('CFAF_to_'+n,cf,b)
report('AT_B25_to_TUN_B25',p25.read_bytes(),t25.read_bytes())
report('AT_B20_to_TUN_B20',p20.read_bytes(),t20.read_bytes())
