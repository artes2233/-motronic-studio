from pathlib import Path
import hashlib, json
p=Path(__file__).resolve().parent
root=p.parent
public=(p/'BMW_405_1740352_1267357951.bin').read_bytes()
sha=lambda x: hashlib.sha256(x).hexdigest()
assert len(public)==65536
lo,hi=public[:32768],public[32768:]
assert lo==hi==(root/'temp_audit'/'7951.bin').read_bytes()
out={'size':len(public),'sha256':sha(public),'each_half_sha256':sha(lo),'each_half_md5':hashlib.md5(lo).hexdigest(),'duplicates':True,'comparison':{}}
for k,f in [('CFAF','temp_audit/7951.bin'),('B20_AT','stock25/b20/7951.bin'),('B25_AT','stock25/b25/7951.bin')]:
 d=(root/f).read_bytes()
 assert len(d)==32768
 out['comparison'][k]={'diff_total':sum(a!=b for a,b in zip(d,lo)),'diff_8000_E9FF':sum(a!=b for a,b in zip(d[:0x6a00],lo[:0x6a00])),'sha256':sha(d),'fields':{f'{a+0x8000:04X}':{'hex':d[a:a+4].hex(),'be32':int.from_bytes(d[a:a+4],'big')} for a in (0x7eca,0x7ed0,0x7ed4)}}
assert out['comparison']['CFAF']['fields']['FED4']['be32']==1744520
print(json.dumps(out,indent=2))
