import sqlite3,hashlib,pathlib,sys,shutil
src,dst=map(pathlib.Path,sys.argv[1:3])
assert not dst.exists()
def sha(p):
 with p.open("rb") as f:return hashlib.file_digest(f,"sha256").hexdigest()
assert sha(src)=="646a9283d222a941a5e7418b662115f0d928f1c5fdc558766acf8034dae11c1d"
shutil.copyfile(src,dst)
with sqlite3.connect(dst) as c:
 c.execute("pragma foreign_keys=on")
 s=c.execute("select id,content from sources where sha256=?",("ac24cc45b1978ba0ffee7049751955e4a87291c671c1b22727fdf01292e74e19",)).fetchall()
 assert len(s)==1 and hashlib.sha256(s[0][1]).hexdigest()=="ac24cc45b1978ba0ffee7049751955e4a87291c671c1b22727fdf01292e74e19"
 sid=s[0][0]
 claim='Archived stock B25 warm700 matched P23 shift: 615/615 non-FF DDEB writes follow preceding E3FC slot. Paired mask FF XOR ((1<<(slot%3))|(1<<(slot%3+3))); locked single FF XOR (1<<slot). Treatment 6 paired before E1CD A8.6 set at2430584,199 single after; first single at2531858 (+101274 model ticks). Six command slot changes before lock,200 after;207/207 five-byte frame words equal. Base and negative command/frame logs identical.'
 scope='VERIFIED_ARCHIVED_TRACE; source SHA ac24cc45b1978ba0ffee7049751955e4a87291c671c1b22727fdf01292e74e19; PC bytes verified from B25 SHA57302f5be00760fae50a1a4e033a19ba7206b0709201f44d5e21f086f4536822. Prior E3FC command temporal association only; no causal D9 claim, no physical channel/cylinder mapping or new VM. Source already imported; no source or trace duplication.'
 c.execute("insert into kb15_evidence(artifact,source_id,pc,claim,scope) values(?,?,?,?,?)",("Motronic_405_Warm_Phase_Native_VM.zip",sid,"E1CD/E3FC/E401/DDEB",claim,scope))
 c.execute("insert into findings(topic,description,status,source_id) values(?,?,?,?)",("Warm phase command-slot mask temporal audit",claim+" "+scope,"VERIFIED_ARCHIVED_TRACE",sid))
 assert c.execute("pragma integrity_check").fetchall()==[("ok",)]
 assert c.execute("pragma foreign_key_check").fetchall()==[]
print("PASS +1 evidence +1 finding; no source/trace duplication; SHA",sha(dst))
