#!/usr/bin/env python3
"""Verify selected defensive stock-document anchors; never execute ROM or use I/O."""
import csv
import hashlib
import pathlib
import sqlite3
import sys

PINS=('d95cf9e9c768a7a85798f5c9a89ca834870e6270599c196945c62e8862577909',
      '57302f5be00760fae50a1a4e033a19ba7206b0709201f44d5e21f086f4536822',
      '5923ed1baf97bf52dcd9b01f62e9414239412af846ad310ae63c539a473e61b8')
PCS="""8001 8005 8009 800D 8015 8019 801D 8020 803B 803E 8562 8569 8593 8596
85A3 85A8 85AD 85B2 85D8 85DD 85E2 85E7 861A 861E 8623 8628 862D 86DD 86E5 86E8
8712 8718 8724 8925 8B53 8B58 8B5D 8B62 8B72 8B76 8B7A 8B7D 8B7F 8B83
8C05 8C1D 8C74 8C78 8C7D 8C80 8C83 8C88 8C8B 8C8E 8CA1 8CA8 8CC6 8CCE
8CD6 8CD9 8CE0 8FB0 8FB8 8FBD 8FC6 8FCE 8FD3 90DF 90E4 90E7 90EE 90F8 9107
9136 913B 913E 9143 9146 914D 9157 9166 919C 91A2 91AA 91F8 91FB 91FE 9203
9206 9245 9280 92AE 92B9 92C3 92CA 92D4 92E0 92F9 9330 9333 933D 9451 9455
9458 945D 9464 9469 946C 9476 9479 9483 949A 94A8 94B7 94C3 94CF 94E2 94EE
9504 950D 951C 9522 952D 953C 9542 9545 954A 954F 9557 95FC 9605 9608 960D
9611 9625 9637 963C 9640 9647 9673 9677 967A 967F 96AC 96B1 972E 9732 9764
976C 976F 9772 9775 9777 977F 9782 9796 979E 97D4 97EF 981D 9827 9835 983C
9852 985A 991D 9946 9959 996E 999F 99A6 99C0 99CD 99DD 99E2 9A0C 9A10 9A21
9AA1 9ADB 9AE0 9AE3 9AFD 9B03 9B9A 9B9F 9C5D 9C86 9D51 9DD3 9E0C 9E12
9E17 9E1C 9E21 9E2B 9E3B 9E50 9E62 9E6A 9EB6 9EC6 9ED3 9ED8 9EFE 9F03
9F0D 9FB4 9FB9 9FF7 A002 A008 A014 A019 A01B A020 A022 A031 A039 A04B A058
A070 A075 A07A A084 A08A A08F A09E A0C3 A0D9 A0F7 A0FD A108 A153 A15B A160
A164 A1B1 A1BE A1CC A1DA A1DE A1EF A1F5 A209 A247 A25B A275 A283 A288 A28C
A290 A298 A29C A2A1 A2A6 A2B7 A2C5 A2CC A2DF A2EB A300 A343 A353 A362 A386
A389 A395 A398 A39A A3B3 A3C4 A3CC A3CF A3F3 A416 A43A A440 A449 A465 A46C
A47B A480 A60E A64A A656 A660 A665 A66E A673 A678 A6AC A72F A740 A780 A788
A78C A799 A79E A7A2 A7C0 A7CD A7D7 A842 A859 A8E4 A8E8 A917 A926 A930 A937
A93C A93F A94B AAC3 AAD7 AB29 AB3D ADEF B339 B344 B34E B35E B378 B398 B3C0
B3C6 B3D8 B3ED B3F1 B459 B45C B45D B466 B46F B63E B70A B70F B719 B720
BEC9 BECE BEEE BFF5 C05C D347 D389 D390 D3A6 D440 D5C7 D604 D609 E4D5 3982 39A0""".split()
def sha(p):
    with p.open('rb') as f:
        return hashlib.file_digest(f,'sha256').hexdigest() if hasattr(hashlib,'file_digest') else hashlib.sha256(f.read()).hexdigest()
if __name__=='__main__':
    if len(sys.argv)!=4: raise SystemExit('extract_byte_witnesses.py exact-kb44.sqlite B25.bin mask.bin')
    p,b,m=map(lambda x:pathlib.Path(x).resolve(),sys.argv[1:])
    if tuple(sha(x) for x in (p,b,m))!=PINS: raise ValueError('EXACT_SOURCE_PINS')
    rom,mask=b.read_bytes(),m.read_bytes()
    c=sqlite3.connect(p.as_uri()+'?mode=ro&immutable=1',uri=True)
    c.execute('pragma query_only=ON')
    w=csv.writer(sys.stdout,lineterminator='\n');w.writerow(('cpu_pc','region','instruction_bytes','assembly','proof'))
    for pc in sorted(set(PCS)):
        n=int(pc,16)
        row=c.execute('select bytes,assembly from instructions where address=?',(n,)).fetchone()
        if row is None:
            row=c.execute('select bytes,assembly from cfg_candidate_v14 where address=?',(n,)).fetchone()
        if not row and pc=='E4D5':
            # Byte string independently published by KB44 source110/README.
            row=(bytes.fromhex('C301D84442'),'ST R42, [44D8] (FuelFinal source110)')
        if not row:
            raise ValueError('MISSING_ANCHOR '+pc)
        blob,asm=row
        if isinstance(blob,str):blob=bytes.fromhex(blob)
        base,mem=(0x2000,mask) if n<0x8000 else (0x8000,rom)
        if blob!=mem[n-base:n-base+len(blob)]:raise ValueError('BYTE_MISMATCH '+pc)
        w.writerow((pc,'mask' if base==0x2000 else 'B25',blob.hex().upper(),asm,'EXACT_BYTE_ONLY'))
