"""Usage: python3 replay.py B25.bin mask.bin NEW_DIRECTORY"""
from pathlib import Path
import hashlib,json,os,subprocess,sys,tempfile
root=Path(__file__).resolve().parent
bank,mask,dest=[Path(v).resolve() for v in sys.argv[1:]]
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
assert sha(bank)=='57302f5be00760fae50a1a4e033a19ba7206b0709201f44d5e21f086f4536822'
assert sha(mask)=='5923ed1baf97bf52dcd9b01f62e9414239412af846ad310ae63c539a473e61b8'
assert mask.read_bytes()[0x70:0x72]==bytes.fromhex('6e89')
assert sha(root/'src/core58.inc')=='677764b9568f6fba9cd00bd2acfce585ea232411d70e4f714c6082d4395bd856'
with tempfile.TemporaryDirectory() as tmp:
    exe=Path(tmp)/'native'
    subprocess.run(['g++','-O2','-std=c++17','-fwrapv',root/'src/main.cpp','-o',exe],check=True)
    r=subprocess.run([exe,bank,mask,root/'passive.csv',dest,'4000000','0','0','43'],capture_output=True,env={'PATH':os.environ['PATH']},check=True)
    assert r.stderr==(root/'evidence/final.log').read_bytes()
    for name in ['wire.csv','client.csv','serial.csv','lattice.csv','snapshot_read.csv','summary.txt']:
        assert (dest/name).read_bytes()==(root/'evidence'/name).read_bytes(),name
    subprocess.run([sys.executable,root/'check.py',dest],check=True)
