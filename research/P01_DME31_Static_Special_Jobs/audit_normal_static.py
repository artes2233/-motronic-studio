"""Static-only DIOLUM normal DME31 jobs and stock 405 handler checks.
Run at project root: PYTHONPATH=agent_online51 python3 -B audit_normal_static.py.
Reads PRG/mask/ROM bytes only, does not load BMW interpreter or run VM."""
from pathlib import Path
from collections import Counter
from hashlib import sha256
from struct import unpack_from
from best1_reader import extract,dcode
import json
P={
 'diolum_dme31/DME31.prg':'e92eeb2b994374e2b6621f5ae73211724488f38ccac21206eea9a2353e5ee47b',
 'diolum_dme31/DME31.IPO':'9027f4615fec7bbe73d34604c82f395c599f08e2fcfe3cb789139800c247e64d',
 'temp_audit/mask.bin':'5923ed1baf97bf52dcd9b01f62e9414239412af846ad310ae63c539a473e61b8',
 'stock25/b20/7951.bin':'e211d46693c03002f74ff6abf4e817d5052e3d758e60141bd312881912644c44',
 'stock25/b25/7951.bin':'57302f5be00760fae50a1a4e033a19ba7206b0709201f44d5e21f086f4536822',
 'temp_audit/7951.bin':'7eba438b820cc14dc31d2b2c44b36c021353f3b859ebb3239bb928cafa862f35',
}
S={p:Path(p).read_bytes() for p in P};assert {p:sha256(x).hexdigest() for p,x in S.items()}==P
prg='diolum_dme31/DME31.prg'; x,j=extract(prg)
a=sorted(j.items(),key=lambda q:q[1]);end=unpack_from('<I',S[prg],0x78)[0]
assert len(a)==34 and end==0x95e8
dec={n:list(dcode(x,k,a[i+1][1] if i+1<len(a) else end)) for i,(n,k) in enumerate(a)}
def sends(n):return [(pc,o[1]) for pc,op,o,_ in dec[n] if op=='xsend']
def lenop(n,k):assert [o[0] for _,op,o,_ in dec[n] if op=='xawlen']==[k.to_bytes(4,'little')]
def op_at(lo,n,op,val):
    assert any(pc==lo and typ==op and o[1]==val for pc,typ,o,_ in dec[n])
ACT={
'STEUERN_EV_1':(0x4D39,0x4D87,0x03,0x80BA,0xFE),
'STEUERN_EV_2':(0x4E64,0x4EB2,0x05,0x80BE,0xEF),
'STEUERN_EV_3':(0x4F8F,0x4FDD,0x04,0x80BC,0xFB),
'STEUERN_EV_4':(0x50BA,0x5108,0x21,0x80BF,0xDF),
'STEUERN_EV_5':(0x51E5,0x5233,0x1F,0x80BB,0xFD),
'STEUERN_EV_6':(0x5310,0x535E,0x20,0x80BD,0xF7),
'STEUERN_TEV':(0x543B,0x5489,0x24,0x80B5,None),
'STEUERN_LL_STELLER':(0x5566,0x55B4,0x1D,0x80B6,None),
'STEUERN_LSH':(0x5691,0x56DF,0x25,0x80B7,None),
}
for n,(entry,pc,o,slot,mask) in ACT.items():
 assert j[n]==entry and sends(n)==[(pc,bytes((4,0,4,o)))]
 assert n.encode() in S['diolum_dme31/DME31.IPO']
 lenop(n,1);op_at(pc+0x4a,n,'move',9)
 assert {o[1] for _,p,o,_ in dec[n] if p=='move' and isinstance(o[1],bytes)} >= {b'ERROR_NACK\0',b'OKAY\0'}
assert sends('IDENT')==[(0xb57,b'\x03\x00\x00')];lenop('IDENT',5);op_at(0xba0,'IDENT','move',0xf6)
assert sum(op=='srevrs' for _,op,_,_ in dec['IDENT'])==4
assert [(pc,o[1]) for pc,op,o,_ in dec['IDENT'] if op=='move' and o[1] in (3,10,16,29,39,45,7)]==[(0xc7d,3),(0xc87,10),(0xc95,3),(0xc9c,10),(0xd7f,16),(0xd89,10),(0xd97,16),(0xd9e,10),(0xe7a,29),(0xe84,7),(0xe92,29),(0xe99,7),(0xf6d,39),(0xf77,3),(0xf85,39),(0xf8c,3),(0x105f,45),(0x1069,3),(0x1077,45),(0x107e,3)]
assert sends('FS_LOESCHEN')==[(0x4c5d,b'\x03\x00\x05')];lenop('FS_LOESCHEN',1)
assert sends('UPROG_EIN')==[(0x8a8f,b'\x03\x00\x0b')];lenop('UPROG_EIN',1);op_at(0x8ad8,'UPROG_EIN','move',0xfa)
assert sends('UPROG_AUS')==[] and x[0x8d88:0x8d8b]==bytes.fromhex('74 30 10')
assert x[0x8d4e:0x8d51]==bytes.fromhex('74 30 10')
op_at(0x8c4f,'UPROG_EIN','move',b'0.0005\0');op_at(0x8d0a,'UPROG_EIN','move',2)
assert sends('DIAGNOSE_ENDE')==[(0x950c,b'\x03\x00\x06')]
for n,ops in dec.items():
 for pc,o in sends(n):
  if isinstance(o,bytes):assert o[2]!=0x0c
assert {n for n in j if any(q in n for q in ('ADAPT','LERN','PROGRAMM','ABGLEICH'))}=={'CO_ABGLEICH_LESEN','CO_ABGLEICH_VERSTELLEN','CO_ABGLEICH_PROGRAMMIEREN'}
def check(v,base,anchors):
 for k,h in anchors.items():
  b=bytes.fromhex(h);assert v[k-base:k-base+len(b)]==b,(hex(k),h,v[k-base:k-base+len(b)].hex())
def j16(v,base,k,op):
 i=k-base;assert v[i]==op
 return (k+3+int.from_bytes(v[i+1:i+3],'little',signed=True))&0xffff
M=S['temp_audit/mask.bin']
MA={
0x25E4:'9b01b84600',0x25EE:'c701b84600',0x2656:'9b016d8026',0x265D:'8b01724400',
0x2666:'9140c7',0x2669:'b30177461c',0x266E:'c701b8461c',0x2673:'b103e2',
0x2BDB:'b1031cc70194461c',0x2BE3:'b30172801c',
0x3087:'b301b8461c',0x3098:'9b01b5801c',0x30AB:'c70102601d',0x30B9:'c701026000',
0x30C7:'9b01b6801c',0x30D7:'a1941186',0x30E4:'a1f40186',0x30F1:'9b01b7801c',
0x3101:'71bfa7c7010010a7',0x3112:'9140a7c7010010a7',
0x318E:'b1fe1e9b01ba801c',0x3198:'b1fd1e9b01bb801c',0x31A2:'b1fb1e9b01bc801c',
0x31AC:'b1f71e9b01bd801c',0x31B6:'b1ef1e9b01be801c',0x31C0:'b1df1e9b01bf801c',
0x31CA:'36c70b',0x322B:'c70140601e',
0x2678:'9b01748026',0x267F:'b108e2c701b74600',
0x2F62:'c30100441c',0x2F67:'b31cf11ec70169001e',
0x2F70:'b31cf21ec70168001e',0x2F79:'b31cf36bb31cf46a',
0x2695:'9b01688026',0x269C:'b102e2c701b74600',
0x294C:'a1f6fd1eb10ae0',0x2958:'a100fe1eb10ae0',0x2964:'a10afe1eb107e0',0x2970:'a111fe1eb103e0',0x297C:'a114fe1eb103e0',
0x262D:'9b016e8026',0x2634:'a112401cc30102411c',0x396B:'a30102411c',
0x3976:'8902411cdb05c21d00',0x2618:'9b016c8026',0x261F:'8b01724400',0x2628:'b10ae2',
}
check(M,0x2000,MA)
assert j16(M,0x2000,0x2837,0xef)==0x8029 and j16(M,0x2000,0x2e21,0xef)==0x2083
assert j16(M,0x2000,0x263d,0xef)==0x396b and j16(M,0x2000,0x31d2,0xef)==0x31e1
ra={0x8068:'000102030c0405070608090a0b212223',0x8072:'09',0x8081:'fa',0x8083:'f6',
    0x802C:'f0',0x8032:'f0',0x8035:'f0',0xB96D:'9908e2',0xB965:'990ae2',
    0xBB59:'a196467ab30181801dc67b1d',0xBB65:'b301b7461c98001c',0xBB6F:'b10f1dc70194461d',
    0xBB77:'b30159fe1dc67b1db3015afe1dc67b1d',0xBB87:'b10ae0a30100441e690f001e',
    0xFE59:'7fb4'}
ids={}
for p in ('stock25/b20/7951.bin','stock25/b25/7951.bin','temp_audit/7951.bin'):
 b=S[p];check(b,0x8000,ra)
 for k,op,t in ((0x8029,0xe7,0xb955),(0xb96a,0xe7,0xbac9),(0xb972,0xe7,0xbb52),(0xbb56,0xef,0x2ef3),(0xbb4f,0xe7,0x2dfa),(0xbb9c,0xe7,0x2e98)):
  assert j16(b,0x8000,k,op)==t,(hex(k),hex(j16(b,0x8000,k,op)),hex(t))
 for name,(_,pc,selector,slot,imask) in ACT.items():assert b[slot-0x8000]==selector
 v=[b[p-0x8000:p-0x8000+n] for p,n in ((0xfdf6,10),(0xfe00,10),(0xfe0a,7),(0xfe11,3),(0xfe14,3))]
 assert v==[b'5040021620',b'1597537621',b'2530471',b'301',b'\xff'*3]
 ids[p]=[x[::-1].decode('ascii') for x in v[:4]]+[v[-1].hex()]
def serial(obj):
 if isinstance(obj,bytes):return obj.hex()
 raise TypeError(type(obj))
print(json.dumps({'scope':'static_only_no_Kline_or_VM_execution','input_sha256':P,'jobs':a,
 'actuator_entries':ACT,'checked_mask_anchor_count':len(MA),'checked_stock_ranges_per_ROM':len(ra),
 'complete_PRG_xsend_map':{n:sends(n) for n in j if sends(n)},
 'ident_decoder_expected_from_ROM':ids,'UPROG_page0_header_expected_from_ROM':'7fb4',
 'reported_display_convention_V':'16.346','adaptor_API_argument_not_measured':16346},
 default=serial,indent=2))