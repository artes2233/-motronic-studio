from pathlib import Path
import sys
sys.path.insert(0,str(Path(__file__).resolve().parent.parent/'ENG7951'))
from RM_test import Board,FILE,u
def verify(b):
 d=Board(FILE.read_bytes());m=d.m
 m[32768:]=b
 assert m[0xeace:0xead0]==bytes([2,2])
 m[0xcd]=255;m[0x4651]=255;d.put(0x8c,0)
 for ceiling in (2,3,255):
  m[0xeacf]=ceiling
  for load in range(256):
   m[0xc2]=0;m[0xd2]=load
   d.run(0xccf4,{0xcd40,0xcd46})
   assert bool(m[0xc2]&4)==(2<=load<ceiling)
 m[0xeacf]=2
 cases=0
 for speed in [0,4000,24000,28000,65535]:
  limit=speed*u(m,0xebb8)//65536
  low,high=u(m,0xebb6),u(m,0xebb4)
  for adc in range(256):
   val=u(m,0xebfc+2*adc)
   for count in (0,199,200):
    m[0xb6]=0;m[0x27]=0;m[0x46c6]=count;d.put(0x457c,val);d.put(0x4472,speed)
    path=d.run(0xc35b,{0xc3a7,0xc3a9,0xc3b8,0xc3e9})
    expected=0xc3b8 if val<low else 0xc3a9 if val>high else 0xc3e9 if val<=limit else 0xc3a9 if count+1>m[0xebd4] else 0xc3a7
    assert expected==path,(speed,adc,val,limit,expected,path)
    cases+=1
 return cases
if __name__=='__main__':
 for p in Path('Banks').glob('*.dat'):print(p.name,verify(p.read_bytes()))
