import sqlite3, hashlib, pathlib, sys
p=pathlib.Path(__file__).resolve().parent
sha=lambda b:hashlib.sha256(b).hexdigest()
expected={6:('mask.bin','5923ed1baf97bf52dcd9b01f62e9414239412af846ad310ae63c539a473e61b8'),14:('b20.bin','e211d46693c03002f74ff6abf4e817d5052e3d758e60141bd312881912644c44'),15:('b25.bin','57302f5be00760fae50a1a4e033a19ba7206b0709201f44d5e21f086f4536822'),16:('cfaf.bin','7eba438b820cc14dc31d2b2c44b36c021353f3b859ebb3239bb928cafa862f35')}
db=pathlib.Path(sys.argv[1]).resolve();c=sqlite3.connect(db.as_uri()+'?mode=ro',uri=True);assert c.execute('pragma integrity_check').fetchall()==[('ok',)];assert not c.execute('pragma foreign_key_check').fetchall()
(p/'inputs').mkdir(exist_ok=True)
for i,(n,h) in expected.items():
 sh,b=c.execute('select sha256,content from sources where id=?',(i,)).fetchone();assert sh==h and sha(b)==h;(p/'inputs'/n).write_bytes(b)
print('Original source SHA and SQLite checks PASS')
