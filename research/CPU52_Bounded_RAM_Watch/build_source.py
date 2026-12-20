#!/usr/bin/env python3
"""Build candidate source from three pinned archives, without overwriting originals."""
import sys, hashlib, zipfile
from pathlib import Path
PINS=('662a2bf73b80e5afe821ee211a8d9b92fd03738a3056d0a48afb1ffda3e93b57','b13d7b0c2d484e7ce22c80e47d162d4e036be9ca277aa0310495158e4559344c','1d971720bf659e22de61bb221f80cec9e3cf728d0d856db169c481105f77e890')
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def replace(s,a,b):
    if s.count(a)!=1:raise ValueError('source anchor mismatch: '+a[:80])
    return s.replace(a,b)
def build(paths,out):
    for p,h in zip(paths,PINS):
        if sha(p)!=h:raise ValueError('input SHA: '+str(p))
    out.mkdir(exist_ok=False)
    with zipfile.ZipFile(paths[0]) as stock,zipfile.ZipFile(paths[1]) as bound,zipfile.ZipFile(paths[2]) as cpu:
        for z in (stock,bound,cpu):
            if z.testzip():raise ValueError('CRC failure')
        for n in ('board.inc','core58.inc','bench.cpp'):
            # CPU51 was based on these exact ShareLog sources.
            want={'board.inc':'43dccd6ef6a438e6463002542cb2c17f35a0d325111331a8c3b0534151f07a9b','core58.inc':'9b187a44bfdc9a9ef85ead280b9c55b713756470071bd056a277cbcff9e7c963','bench.cpp':'ce1baa70303b170fa63a200162f39e28c85d07a580e5c7323694c8ff1753e13b'}[n]
            if hashlib.sha256(stock.read(n)).hexdigest()!=want:raise ValueError(n)
        for n in ('board.inc','core58.inc'):(out/n).write_bytes(cpu.read(n))
        (out/'bounded.inc').write_bytes(bound.read('bounded.inc'))
        (out/'watch.inc').write_bytes(Path(__file__).with_name('watch.inc').read_bytes())
        s=cpu.read('bench.cpp').decode()
    a=s.index('// Explicit little-endian'); b=s.index('static ofstream adc_out,write_out;')
    s=s[:a]+'#include "bounded.inc"\n#include "watch.inc"\n'+s[b:]
    s=replace(s,'static ofstream adc_out,write_out;','static bounded::File adc_out,write_out;')
    s=replace(s,'if(argc!=6)throw runtime_error("ROM MASK SCENARIO OUT DURATION_MODEL_CYCLES");','if(argc!=6&&argc!=9)throw runtime_error("ROM MASK SCENARIO OUT DURATION_MODEL_CYCLES [START END HEX_BYTES]");')
    s=replace(s,'if(events.size()>160000)', 'if(argc==9)configure_watch(number(argv[6],stop),number(argv[7],stop),argv[8],stop);\n if(events.size()>160000)')
    s=replace(s,'ofstream trace(','bounded::File trace(')
    s=replace(s,'auto summary=ofstream(dir/"summary.txt");','bounded::File summary(dir/"summary.txt");')
    a=s.index(' ramlog.open(dir/"ram_access.bin"');b=s.index('  if(!n||c.cycles>=sampled)',a)
    s=s[:a]+''' if(watch.enabled)watch_open(dir);
 while(c.cycles<stop&&n<14000000){
  if(watch.enabled)watch_boundary(dir,c,n);
  c.trace_step=n;c.trace_phase=0;c.trace_irq=-1;
'''+s[b:]
    s=replace(s,'if(!started||!ended)throw runtime_error("trace window incomplete");','if(watch.enabled){watch_boundary(dir,c,n);watch_finish();}')
    s=replace(s,'summary<<report.str();cout<<report.str();','for(auto* f:{&trace,&frames,&speed,&maps,&diag,&stats,&adc_out,&write_out})f->finish();\n summary<<report.str();summary.finish();cout<<report.str();')
    if 'ofstream' in s:raise ValueError('uncapped stream')
    (out/'bench_watch.cpp').write_text(s,encoding='utf-8',newline='\n')
if __name__=='__main__':
    if len(sys.argv)!=5:raise SystemExit('SHARELOG.zip BOUNDED.zip CPU51.zip NEW_SOURCE_DIR')
    build(list(map(Path,sys.argv[1:4])),Path(sys.argv[4]))
