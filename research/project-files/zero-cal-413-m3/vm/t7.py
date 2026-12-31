import sys;from pathlib import Path;H=str(Path(__file__).resolve().parent);sys.path.insert(0,H)
from cl import *
from scen import drive
from cfg import *
for baud in (10400,2400):
  for echo in (1,0):
    e=Ecu(img(T,baud),baud,echo);e('run 500')
    print(baud,echo,'silent',e.cmd([1],tries=1),'enter',e.enter(),e('rst'))
    print(' rd',e.rd(0xD000,4),'forbidden',e.cmd([2,0,4,1]),e.cmd([2,7,0,1]),'top',e.rd(0xFFF0,16),'m1',e.cmd([7,1]),'m2',e.mode(2))
    print(' dir',b''.join(e.rd(DIR+i,31) for i in range(0,DIRLEN,31))==ROM[DIRROM:DIRROM+310])
    print(' copy',e.copy(SLOT,F0,224),e.ptr(0x62,SLOT),'bad',e.cmd([3,0x40,0x19,1]),e.cmd([4,0,0x1f,0,0xd1,0,3]),e.cmd([5,0x62,0,0,0x18]),e.cmd([3,0xfb,0x1f,1,2]))
    print(' eq',b''.join(e.rd(SLOT+i,32) for i in range(0,224,32))==ROM[F0:F0+224],'tele',e.cmd([6]).hex(' '),'retries',e.retries,e('rst'))
