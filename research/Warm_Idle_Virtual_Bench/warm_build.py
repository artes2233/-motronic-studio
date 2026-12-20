#!/usr/bin/env python3
from pathlib import Path
import sys
source=Path(sys.argv[1]);dst=Path(sys.argv[2]);s=source.read_text()
def patch(a,b):
 global s
 if s.count(a)!=1:raise ValueError(a)
 s=s.replace(a,b)
patch('!(e.kind=="BOARD"||e.kind=="HSI"||e.kind=="P23"||e.kind=="ADC")',
      '!(e.kind=="BOARD"||e.kind=="HSI"||e.kind=="P23"||e.kind=="ADC"||e.kind=="MUX")')
patch('(e.kind=="ADC"&&e.t!=0))throw runtime_error("base tape must have initial-only ADC; runtime steps use queue");',
      '((e.kind=="ADC"||e.kind=="MUX")&&e.t!=0))throw runtime_error("initial-only ADC/MUX tape; runtime steps use queue");')
patch(' ofstream trace(dir/"trace.csv")', ''' ofstream idle(dir/"idle_gate.csv");
 if(!idle)throw runtime_error("idle observer open");
 idle<<"cycle;point;next;old_b6;b6;r27;a8;a9;4006;400e;400f;bd;cd;d0;d2;d4;w4472;r8c;r1c;457c;463c;463d;46d0;46d1;44f0;44d8\\n";
 ofstream trace(dir/"trace.csv")''')
patch('4526;4528;452A;452C\\n";','4526;4528;452A;452C;D0;400F;BD;463C;463D;46D0;46D1;44F0\\n";')
patch('w(0x4526),w(0x4528),w(0x452a),w(0x452c)})','w(0x4526),w(0x4528),w(0x452a),w(0x452c),r(0xd0),r(0x400f),r(0xbd),r(0x463c),r(0x463d),r(0x46d0),r(0x46d1),w(0x44f0)})')
patch('oldEnd=w(0x4102),a8=r(0xa8);','oldEnd=w(0x4102),a8=r(0xa8),oldB6=r(0xb6),oldR1C=w(0x1c);')
patch('  if(c.PPC==p){\n   if(p==0xdae4)', '''  if(c.PPC==p){
   if(oldB6!=r(0xb6)||p==0xc12f||p==0xc135||p==0xc138||p==0xc13a||p==0xc160||p==0xc165||p==0xc168||p==0xc16f||
       p==0xb87b||p==0xb880||p==0xcfde||p==0xe1cb){
    idle<<dec<<t<<';'<<hex<<p<<';'<<c.PC<<dec;
    for(auto z:{oldB6,r(0xb6),r(0x27),r(0xa8),r(0xa9),r(0x4006),r(0x400e),r(0x400f),r(0xbd),r(0xcd),
                r(0xd0),r(0xd2),r(0xd4),w(0x4472),w(0x8c),oldR1C,w(0x457c),r(0x463c),r(0x463d),
                r(0x46d0),r(0x46d1),w(0x44f0),w(0x44d8)})idle<<';'<<z;
    idle<<'\\n';
   }
   if(p==0xdae4)''')
dst.write_text(s)

