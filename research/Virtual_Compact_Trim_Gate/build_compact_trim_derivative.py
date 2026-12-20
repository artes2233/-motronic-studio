"""Build private executable VM inputs for an OFFLINE derivative only. Never for flashing."""
from pathlib import Path
import hashlib,json,sys
P=Path("compact_stock_case.cpp")
C=Path("p05_tau/package/src/core58.inc")
STOCK=Path("stock25/b25/7951.bin")
MASK=Path("temp_audit/mask.bin")
SCEN=Path("compact_fast_1745/scenario.csv")
ds=Path(sys.argv[2]) if len(sys.argv)>2 else Path('compact_trim_mode_lab')
def sha(b):return hashlib.sha256(b).hexdigest()
pins={P:'207b9644f1e9e6078935d4ef3f5db59873fa209b1ab933e7538036cb65bb81b1',
      C:'677764b9568f6fba9cd00bd2acfce585ea232411d70e4f714c6082d4395bd856',
      STOCK:'57302f5be00760fae50a1a4e033a19ba7206b0709201f44d5e21f086f4536822',
      MASK:'5923ed1baf97bf52dcd9b01f62e9414239412af846ad310ae63c539a473e61b8',
      SCEN:'343538fe8ca494390941bdf3cbb60a04b8ae86413467fb16e1028e5585e60ce4'}
assert all(sha(p.read_bytes())==s for p,s in pins.items())
b=STOCK.read_bytes(); d=bytearray(b); m=MASK.read_bytes()
end=int.from_bytes(b[0x7DDE:0x7DE0],'big')-0x8002
assert end==0x799c and b[0x6af8]==0x7c and b[end:end+2]==bytes.fromhex('cf78')
def ck(img):
 return (sum(m[0x80:])&65535,sum(img[:0x6A00])&65535,sum(img[0x6A00:end])&65535)
assert ck(b)==(0x5089,0x8503,0xcf78)
assert int.from_bytes(b[0x7ffa:0x7ffc],'little')==ck(b)[0]
assert int.from_bytes(b[0x7ffc:0x7ffe],'little')==ck(b)[1]
d[0x6af8]=0xfc
s=ck(d)
assert s==(0x5089,0x8503,0xcff8)
d[end:end+2]=s[2].to_bytes(2,'big')
delta=[(i+0x8000,a,j) for i,(a,j) in enumerate(zip(b,d)) if a!=j]
assert delta==[(0xeaf8,0x7c,0xfc),(0xf99d,0x78,0xf8)]
assert sha(d)=='38606baf394d888f4f10ffb4e5fa34331c0830227021fe9b836eca5393d0a641'
assert d[:0x6a00]==b[:0x6a00] and d[0x799e:]==b[0x799e:]
# Byte references pinned to exact code, independent of execution.
for a,bb in {
 0x8DEC:'b369f8001c',0x8DF1:'371c08',0x8DF4:'32b905',0x8DF7:'9104c7',0x8DFC:'71fbc7',
 0xA362:'af0103431c',0x9B83:'b301044349',0xB7BA:'7701054324',0xD3BA:'7701064327',0xE634:'bf3907433e',
 0xB466:'efd501',0xB727:'9b1e0126',0xB72D:'9a1e27'}.items():
 r=bytes.fromhex(bb);assert b[a-0x8000:a-0x8000+len(r)]==r,hex(a)

def sub(a,x,y):
 assert a.count(x)==1,(x,a.count(x))
 return a.replace(x,y)
core=sub(C.read_text(),
 'if(ram_observer && PPC==0x2d5a)ram_observer(cycles,PPC,a,mem[a],false);}if(a>=0x18',
 'if(ram_observer && (PPC==0x2d5a||(a>=0x4303&&a<=0x430e)))ram_observer(cycles,PPC,a,mem[a],false);}if(a>=0x18')
src=P.read_text()
src=sub(src,'static ofstream ser;',r'''static ofstream ser,trimlog;
static const mcs96_device* observe_dev;
static bool unexpected_trim=false;
static void trim_record(u64 t,u16 pc,u16 a,u8 v,bool wr){
 if(a<0x4303||a>0x430e)return;
 const auto &c=*observe_dev;
 trimlog<<dec<<t<<';'<<hex<<pc<<';'<<(wr?'W':'R')<<';'<<a<<';'<<unsigned(v)<<';'<<unsigned(c.mem[0xc7])
  <<';'<<unsigned(c.mem[0xb9])<<';'<<unsigned(c.mem[0x68]+256*c.mem[0x69])<<'\n';
 const u8 neutral=a==0x4303?0x1e:a<=0x4306?0x80:0;
 bool named_consumer=pc==0xa362||pc==0x9b83||pc==0xb7ba||pc==0xd3ba||pc==0xe634;
 // Initial RAM setup writes before any trim enable are not live corrections.
 if(v!=neutral && ((wr&&(c.mem[0xb9]&4))||(!wr&&named_consumer)))unexpected_trim=true;
}''')
src=sub(src,' c.serial_observer=txlog;',r''' c.serial_observer=txlog;
 trimlog.open(out/"trim.csv");trimlog<<"cycle;pc;rw;address;value;c7;b9;r68\n";
 observe_dev=&c;c.ram_observer=trim_record;''')
src=sub(src,'case 0x3048:case 0x8df7:return true;',r'''case 0x3048:case 0x230a:
   case 0x8dec:case 0x8df1:case 0x8df4:case 0x8df7:case 0x8dfc:
   case 0xb466:case 0xb63e:case 0xb732:case 0xb74f:case 0xb755:case 0xb75b:
   return true;''')
src=sub(src,'   if(r!=c.resets){status="reset_fail";break;}',r'''   if(unexpected_trim){status="nonneutral_trim_unexpected";break;}
   if(r!=c.resets){status="reset_fail";break;}''')
# Existing output now also carries runtime-selected calibration source/checksum status.
src=sub(src,' for(unsigned i=0;i<counts.size();++i)',r''' summary<<"final_r68_hex="<<hex<<w(c,0x68)<<" selected_f8_byte_hex="<<unsigned(c.mem[(w(c,0x68)+0xf8)&65535])
   <<" final_4004_hex="<<unsigned(c.mem[0x4004])<<dec<<'\n';
 for(unsigned i=0;i<counts.size();++i)''')
meta=dict(mode='private_virtual_only',pins={str(p):s for p,s in pins.items()},
 derivative_checksum16=dict(mask=f'{s[0]:04x}',external_code=f'{s[1]:04x}',external_calibration=f'{s[2]:04x}'),
 derivative_sha256=sha(d),changed_cpu_bytes=[(f'{a:04x}',f'{old:02x}',f'{v:02x}') for a,old,v in delta],
 observer_only_core_sha256=sha(core.encode()),runner_sha256=sha(src.encode()),
 actual_validation_pending=True,original_untouched=True,do_not_flash=True)
print(json.dumps(meta,indent=2))
if sys.argv[1]=='syntax':
 import subprocess
 completed=subprocess.run(['g++','-std=c++17','-fwrapv','-Ip05_tau/package/src','-fsyntax-only','-x','c++','-'],
      input=sub(src,'#include "core58.inc"',core).encode(),check=True)
elif sys.argv[1]=='build':
 ds.mkdir()
 (ds/'manifest.json').write_text(json.dumps(meta,indent=2)+'\n')
 (ds/'core58.inc').write_text(core)
 (ds/'runner.cpp').write_text(src)
 (ds/'DERIVATIVE_VM_ONLY_DO_NOT_FLASH.bin').write_bytes(d)
else:raise ValueError(sys.argv[1])


