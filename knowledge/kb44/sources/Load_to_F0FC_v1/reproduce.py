"""python3 reproduce.py DOT49.zip NEW_DIRECTORY"""
from pathlib import Path
import hashlib, os, shutil, subprocess, sys, tempfile, zipfile
src=Path(__file__).resolve().parent
archive=Path(sys.argv[1]).resolve()
out=Path(sys.argv[2]).resolve();out.mkdir(exist_ok=False)
if hashlib.sha256(archive.read_bytes()).hexdigest()!='562c23131ea6e72b30d449ad5f70b9ac1956be9b29dee52c31da5fa7a4c9138b':
    raise ValueError("DOT49 digest mismatch")
def run(args,stdout=None):
    subprocess.run(args,check=True,stdout=stdout,stderr=subprocess.PIPE,env={'PATH':os.environ['PATH'],'GROUP_MODE':'0','LC_ALL':'C'})
with tempfile.TemporaryDirectory() as tmp:
    root=Path(tmp)
    with zipfile.ZipFile(archive) as z:z.extractall(root)
    main=root/'observed.cpp'
    run([sys.executable,src/'instrument.py',root/'coord49/main.cpp',main])
    for name,cpp in [('bounds',src/'bounds.cpp'),('observe',main)]:
        run(['g++','-O2','-fwrapv','-std=c++17',*['-I'+str(root/path) for path in ('coord47/candidate','coord47/deps','coord47')],cpp,'-o',root/name])
    for tag,bank in [('b20','stock25/b20/7951.bin'),('b25','stock25/b25/7951.bin'),('cfaf','temp_audit/7951.bin')]:
        rom=root/bank;mask=root/'temp_audit/mask.bin'
        with (out/(tag+'.bounds.csv')).open('wb') as f:run([root/'bounds',rom,mask],f)
        run([root/'observe',rom,mask,root/'coord49/scenario.csv',out/('final_'+tag),'5000000','0','0','16'],subprocess.DEVNULL)
    run([sys.executable,src/'verify.py',out,archive])
