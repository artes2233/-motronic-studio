"""Клиент ms40_check.py против виртуального ЭБУ: python3 test_client.py"""
import sys,os,json
D=os.path.dirname(os.path.abspath(__file__));sys.path.insert(0,os.path.join(D,'..','src'))
from steady import *;import ms40_check as C
class EmuLine:
    def __init__(s,e,gap):s.e=e;s.k=Kwp(e,gap);s.k.i=L.emu_txn(e.e)
    def five_baud(s,bits):
        for b in bits:L.emu_port2(s.e.e,0xff if b else 0xef);s.e.run(200)
    def read(s,t):
        try:return s.k._rx(t*1000)
        except KwpErr as x:raise C.Err(str(x))
    def write(s,b):s.k._tx(b)
    def sleep(s,t):s.e.run(t*1000)
F=sys.argv[1:] or ['../firmware/MS40.0_source.bin','../firmware/MS40.0_ONLINE.bin','../tables/online_tables_MS40.0.json','../firmware/MS40.1_source.bin','../firmware/MS40.1_ONLINE.bin','../tables/online_tables_MS40.1.json']
for S,O,J in(F[:3],F[3:]):
    m=json.load(open(J));base=open(O,'rb').read();fu=[t for t in m['tables'] if t['rows']==12 and t['width']==2][0]
    for gap in(1,16):
        e=boot(O);g=Engine(e,900,40);e.run(1000);k=C.Kwp71(EmuLine(e,gap));print(O,'gap',gap,k.connect());print(' ',C.ram_verdict(k))
        n=bytearray(base)
        for i in range(0,384,2):
            a=fu['rom']+i;v=int((n[a]|n[a+1]<<8)*1.1);n[a]=v&255;n[a+1]=v>>8
        n[int(m['const_84'][0],16)+0x54]^=1;n[fu['rom']-2]^=1;n[0x3000]^=1
        ch,out=C.apply(k,m,base,bytes(n));assert out==[0x3000,fu['rom']-2],out
        assert bytes(e.m[fu['ram']+i] for i in range(384))==n[fu['rom']:fu['rom']+384]
        k.watch([0x9a,0x9b]);assert abs(int.from_bytes(k.ask(8)[1],'little')-900)<20
    e=boot(S);k=C.Kwp71(EmuLine(e,1));k.connect();print(' сток:',C.ram_verdict(k))
    try:C.apply(k,m,base,bytes(n));print('НЕТ: сток принял запись');sys.exit(1)
    except C.Err as x:print('  отказ на стоке:',x)
    rom=open(S,'rb').read()
    for nm,ram,al in(('нет ОЗУ',((0x200,0xdff),),0),('зеркало',((0x200,0x1fff if 'MS40.0' in S else 0x1bff),),0x1000)):
        e=ECU(rom,ram,0x2000 if 'MS40.0' in S else 0x1c00)
        for i in range(8):L.emu_adc(e.e,i,0x100)
        L.emu_alias(e.e,al);e.run(28);asic(e,rom);e.run(500);k=C.Kwp71(EmuLine(e,1));k.connect();print(' ',nm,'->',C.ram_verdict(k))
print('ВСЁ ПРОШЛО')
