#!/usr/bin/env python3
from pathlib import Path
import sys
base=Path(sys.argv[1]);dst=Path(sys.argv[2]);s=base.read_text()
def change(a,b):
 global s
 if s.count(a)!=1:raise ValueError(a)
 s=s.replace(a,b)
change(' ofstream idle(dir/"idle_gate.csv");',''' ofstream cam(dir/"cam_phase_native.csv");
 if(!cam)throw runtime_error("P23 phase trace open");
 cam<<"cycle;actual_pc;next;p23_level;before_a8;after_a8;before_a9;after_a9;cd;word4472;t2;slot;400e;before_b6\\n";
 ofstream idle(dir/"idle_gate.csv");''')
change('oldB6=r(0xb6),oldR1C=w(0x1c);','oldB6=r(0xb6),oldR1C=w(0x1c),beforeA9=r(0xa9);\n  auto p23=c.external_p23;')
change('  if(c.PPC==p){\n   if(oldB6', '''  if(c.PPC==p){
   if(p==0xe195||p==0xe198||p==0xe1ab||p==0xe1c2||p==0xe1c5||p==0xe1c8||p==0xe1cb||
      p==0xe1cd||p==0xe1d0||p==0xe1de||p==0x9297){
    cam<<dec<<t<<';'<<hex<<p<<';'<<c.PC<<dec<<';'<<p23<<';'<<a8<<';'<<r(0xa8)<<';'<<beforeA9<<';'
       <<r(0xa9)<<';'<<r(0xcd)<<';'<<w(0x4472)<<';'<<c.t2count<<';'<<r(0x8e)<<';'<<r(0x400e)<<';'<<oldB6<<'\\n';
   }
   if(oldB6''')
dst.write_text(s)

