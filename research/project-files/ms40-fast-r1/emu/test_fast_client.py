#!/usr/bin/env python3
"""Скрипт ms40_fast_check.py против виртуального ЭБУ: python3 test_fast_client.py ПРОШИВКА_СКОРОСТЬ.bin"""
import sys,os
sys.path.insert(0,os.path.join(os.path.dirname(os.path.abspath(__file__)),'..','src'))
from steady import *
from fast import *
import ms40_fast_check as M
class Port:
    """Поддельный COM-порт: эхо K-line и время виртуального ЭБУ"""
    def __init__(s,e,dv):s.e=e;s.q=Fast(e,dv);s.b=b'';s.i=L.emu_txn(e.e)
    def reset_input_buffer(s):s.b=b'';s.i=L.emu_txn(s.e.e)
    def write(s,d):s.e.run(1);s.i=L.emu_txn(s.e.e);s.q.send(d);s.b+=d
    def read(s,n):
        end=s.e.now+400*MS
        while s.e.now<end and len(s.b)<n:
            s.e.run(.1)
            while L.emu_txn(s.e.e)>s.i and L.emu_txt(s.e.e,s.i)+s.q.bit*10<=s.e.now:s.b+=bytes([L.emu_txb(s.e.e,s.i)]);s.i+=1
        o,s.b=s.b[:n],s.b[n:];return o
f=sys.argv[1];bd=int(f.rsplit('_',1)[1][:-4]);e=boot(f);g=Engine(e,2500,400);e.run(1500);p=Port(e,round(750000/bd)-1)
class Tm:
    sleep=staticmethod(lambda x:e.run(x*1000));time=staticmethod(lambda:e.now/MS/1000)
M.time=Tm
for a in(['id'],['log','--count','40'],['test']):print('>',*a);M.main(p,['--port','x','--baud',str(bd)]+a)
