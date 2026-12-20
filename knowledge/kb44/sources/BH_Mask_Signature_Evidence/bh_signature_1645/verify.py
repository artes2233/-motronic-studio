from pathlib import Path
import hashlib,sys
p=Path(sys.argv[1] if len(sys.argv)>1 else 'temp_audit/mask.bin')
b=p.read_bytes()
assert len(b)==8192
assert hashlib.sha256(b).hexdigest()=='5923ed1baf97bf52dcd9b01f62e9414239412af846ad310ae63c539a473e61b8'
assert b[0x70:0x72]==b'\x6e\x89'
assert int.from_bytes(b[0x70:0x72],'little')==0x896e
print({'size':len(b),'offset':hex(0x70),'logical_address':hex(0x2070),'signature':hex(int.from_bytes(b[0x70:0x72],'little')),'CCB':hex(b[0x18]),'start_2080':b[0x80:0x88].hex()})
