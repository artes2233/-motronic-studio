from lib import *
import json
e=Ecu(IMG%2400,2400,0);e('run 500');e.enter()
from functools import reduce
def x(n,p):
    p=bytes(p);f=bytes([0x3C,len(p)])+p+bytes([(sum(p)+len(p))&255,reduce(lambda a,b:a^b,p,len(p))])
    e.tx();e.send(f);e('run 500');print('| %s | `%s` | `%s` |'%(n,f.hex(' ').upper(),e.tx().hex(' ').upper()))
x('ID',[1]);x('READ C000, 4',[2,0,0xc0,4]);x('MODE 2',[7,2]);x('COPY C7F3 в 1A84, 146',[4,0x84,0x1a,0xf3,0xc7,146,0]);x('PTR 003E на 1A84',[5,0x3e,0,0x84,0x1a]);x('WRITE 1A9E: 80 81',[3,0x9e,0x1a,0x80,0x81]);x('PTR с запрещённым адресом',[5,0x3e,0,0,0x18]);x('LEAVE',[8])
e=Ecu(IMG%10400);start(e);e.enter();e('adc 5 300');e('run 500');t=e.cmd([6]);print(t.hex(' '),len(t),[t[0]|t[1]<<8,t[3]|t[4]<<8,t[13]|t[14]<<8],e.w(0x14cc),e.w(0x8a),e.w(0x157a),e.b(0xd7),e.b(0x18b0))
