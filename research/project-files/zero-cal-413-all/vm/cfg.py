"""Адреса для тестов. Образ выбирает переменная T, файл img/T.bin; версия кода определяется сборщиком."""
import os,sys
from pathlib import Path
H=str(Path(__file__).resolve().parent);T=os.environ.get('T','S');sys.path.insert(0,os.environ.get('BUILDER',str(Path(H).parent)))
import build_zero_cal_413 as B
SRC={p.stem:str(p) for p in Path(H+'/img').glob('*.bin')}
ROM=open(SRC[T],'rb').read();P=B.check(ROM);DIRROM,DIRLEN,DIR,SLOT=B.DIR_ROM,B.DIR_LEN,B.DIR,B.SLOT
MODE,SESS,SIG,BOOTS,TAG=B.MODE,B.SESS,B.SIG,B.BOOTS,B.VERSION.decode()
IDX=(0x62,0x64,0xA8,0xAA,0x9A,0x9C,0xBA) if P=='M50' else (0x62,0x64,0xAA,0xAC,0x9C,0x9E,0xBC)   # топливо 2, угол 2, угол полного газа 2, 8x8
w=lambda a:ROM[a]|ROM[a+1]<<8
def size(a): nx=ROM[a+1];ny=ROM[a+3+nx];return 4+nx+ny+nx*ny
maps=[(i,w(DIRROM+i),size(w(DIRROM+i))) for i in IDX]
F0=maps[0][1]
def img(t,b=31250):
    f=f'{H}/out/{t}_{b}.bin'
    if not os.path.exists(f):
        os.makedirs(H+'/out',exist_ok=True);x,_,_=B.patch(open(SRC[t],'rb').read(),{2400:0x4D,10400:0x11,18750:9,31250:5}[b]);g=f+str(os.getpid());open(g,'wb').write(x);os.replace(g,f)
    return f
