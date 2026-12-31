"""Адреса для тестов. Образ выбирает переменная T: S и U = код 0701 (M50TU), A = код 0200 (M3)."""
import os
from pathlib import Path
H=str(Path(__file__).resolve().parent);T=os.environ.get('T','S')
SRC={k:f'{H}/img/{k}.bin' for k in 'SUA'}
M3=T=='A'
ROM=open(SRC[T],'rb').read();DIRROM,DIRLEN,DIR,SLOT=(0xE68A,0x136,0x1942,0x1A78) if M3 else (0xE67E,0x134,0x1940,0x1A74)
IDX=(0x62,0x64,0xAA,0xAC,0x9C,0x9E,0xBC) if M3 else (0x62,0x64,0xA8,0xAA,0x9A,0x9C,0xBA)   # топливо 2, угол 2, угол полного газа 2, 8x8
w=lambda a:ROM[a]|ROM[a+1]<<8
maps=[(i,w(DIRROM+i),n) for i,n in zip(IDX,(224,224,224,224,122,122,84))]
F0=maps[0][1]
def img(t,b=10400): return f'{H}/out/{t}_ZERO_CAL_{"M1" if t=="A" else "R1"}_{b}.bin'
