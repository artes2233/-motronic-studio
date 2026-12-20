import csv,json
from pathlib import Path
p=Path(__file__).resolve().parent
m=Path('temp_audit/mask.bin').read_bytes()
assert m[0x588:0x58b]==bytes.fromhex('ef985a') and 0x258b+int.from_bytes(m[0x589:0x58b],'little',signed=True)==0x8023
assert m[0x5f3:0x5f6]==bytes.fromhex('ef305a') and 0x25f6+int.from_bytes(m[0x5f4:0x5f6],'little',signed=True)==0x8026
assert m[0x5e1:0x5f3]==bytes.fromhex('3e c7 0a 9b 01 b8 46 00 df 08 91 40 c7 c7 01 b8 46 00')
out={}
for n,path in [('b20','stock25/b20/7951.bin'),('b25','stock25/b25/7951.bin'),('cfaf','temp_audit/7951.bin')]:
 r=Path(path).read_bytes(); assert r[0x23:0x29]==bytes.fromhex('e77c38e79c38') and r[0x72]==9 and r[0x75:0x78]==bytes([0x21,0x22,0x23])
 assert all(r[a-0x8000:a-0x8000+5]==bytes([0x9b,1,k,0x80,0x26]) for a,k in [(0xb8c5,0x75),(0xb8d1,0x76),(0xb934,0x77)])
 def w(p):return int.from_bytes(r[p-0x8000:p-0x8000+2],'little')
 assert w(0x829e)==0x20ba and w(0xf8ce+(w(0x829e)&0xff))==0xf838
 assert r[0x386f:0x3885]==bytes.fromhex('39 b6 09 a1 9e 82 1a ef c4 7d 20 05 b3 69 d8 00 49 c7 01 d0 46 49')
 assert r[0x7838:0x783a]==bytes([0xcd,8]) and r[0x7842:0x7844]==bytes([0xd2,8])
 count=steps=0
 with (p/(n+'.csv')).open() as file:
  for row in csv.DictReader(file):
   start,cmd,c7,pending,h23,h26,new,pnew,r26,e2,sp,cycles=map(int,row.values())
   assert (r26,e2,sp)==(cmd,0xa5,0x5000)
   if start==0x25e1:
    assert (h23,h26,new,pnew)==(0,1,c7|(0x40 if pending else 0),0)
   else:
    assert (start,cmd,h23,h26,new,pnew)==(0x2581,9,1,0,c7,pending)
   count+=1;steps+=cycles
 assert count==128
 out[n]={'cases':count,'steps':steps,'F838_data_file':[0x784c,0x788b],'F838_rows_axis_file':[0x783a,0x7841]}
 assert out[n]==out['b20']
(p/'report.json').write_text(json.dumps(out,indent=2)+'\n')
print('PASS',sum(x['cases'] for x in out.values()),sum(x['steps'] for x in out.values()))
