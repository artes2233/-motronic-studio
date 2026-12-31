from kwp import *
import sys
def asic(e,rom):
    for i in range(4):e.m[0x1ed+i]=rom[0xfd6a+i];e.m[0x146+i]=rom[0xfd6e+i]
    e.m[0x1ae]=0x9a      # напряжение питания
def boot(f,ram=None,ms=500):
    rom=open(f,'rb').read();m1=rom[0x2000:0x2002]==b'\x92\x28'
    e=ECU(rom,ram or ((0x200,0x1bff if m1 else 0x1fff),),0x1c00 if m1 else 0x2000)
    for i in range(8):L.emu_adc(e.e,i,0x100)
    e.run(28);asic(e,rom);e.run(ms-28);return e
