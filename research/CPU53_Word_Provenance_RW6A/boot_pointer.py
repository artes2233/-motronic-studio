#!/usr/bin/env python3
"""Fresh unforced B25 boot; no physical ECU or guest writes. Build pinned CPU52."""
import sys, subprocess, zipfile, hashlib, json, csv, io
from pathlib import Path
from audit_words import analyze,write,HDR,WHDR,load,require,PINS,sha
def main():
    watch,full,dot,out=map(Path,sys.argv[1:])
    for p,h in [(watch,PINS['watch']),(full,PINS['full']),(dot,'498e0111d5b1f825e3c5f28a6e654c707bc68c9560ca73ea56dd4ed50ac3576f')]:require(sha(p.read_bytes())==h,'input SHA '+str(p))
    out.mkdir(exist_ok=False);src=out/'src';src.mkdir()
    with zipfile.ZipFile(watch) as z:
        for n in ('bench_watch.cpp','core58.inc','board.inc','bounded.inc','watch.inc'):(src/n).write_bytes(z.read('source/'+n))
    with zipfile.ZipFile(full) as z:(out/'scenario.csv').write_bytes(z.read('base_scenario.csv'))
    with zipfile.ZipFile(dot) as z:
        for n,member,h in [('rom.bin','stock25/b25/7951.bin','57302f5be00760fae50a1a4e033a19ba7206b0709201f44d5e21f086f4536822'),('mask.bin','temp_audit/mask.bin','5923ed1baf97bf52dcd9b01f62e9414239412af846ad310ae63c539a473e61b8')]:
            b=z.read(member);require(sha(b)==h,'ROM pin');(out/n).write_bytes(b)
    exe=out/'worker';subprocess.run(['g++','-O2','-fwrapv','-std=c++17',str(src/'bench_watch.cpp'),'-o',str(exe)],check=True,timeout=90)
    sel=set(range(0x68,0x70));log={}
    for run,extra in [('off',[]),('watch',['0','36000000',','.join(f'{a:04X}' for a in sorted(sel))])]:
        p=out/run;p.mkdir();r=subprocess.run([str(exe),str(out/'rom.bin'),str(out/'mask.bin'),str(out/'scenario.csv'),str(p),'36000000',*extra],capture_output=True,text=True,timeout=90)
        require(r.returncode==0 and r.stdout.startswith('status=complete '),'run '+run+': '+r.stdout+r.stderr);log[run]=r.stdout.strip()
    names=sorted(p.name for p in (out/'off').iterdir());require(len(names)==9,'file count')
    for n in names:require((out/'off'/n).read_bytes()==(out/'watch'/n).read_bytes(),'stock output mismatch '+n)
    p=out/'watch';meta=list(csv.DictReader((p/'ram_window.csv').open(),delimiter=';'));b=(p/'ram_access.bin').read_bytes();s=(p/'ram_start.bin').read_bytes();e=(p/'ram_end.bin').read_bytes()
    st,rows,_,counts,_=analyze(b,s,e,meta,sel)
    write(out/'word_reads.csv',HDR,rows)
    write(out/'classes.csv',['address','writer_class','count'],[[f'{a:04X}',c,n] for (a,c),n in sorted(counts.items())])
    from audit_words import parse,off
    mem=bytearray(s);trans=[];allwrites=[]; last_ptr=None
    for idx,rs in parse(b,sel):
        a=rs[0][4];t,step,pc=rs[0][:3]
        old=int.from_bytes(mem[off(0x6a):off(0x6a)+2],'little')
        if rs[0][8]:
            for r in rs:mem[off(r[4])]=r[10]
            new=int.from_bytes(mem[off(0x6a):off(0x6a)+2],'little')
            if any(r[4] in (0x6a,0x6b) for r in rs):
                allwrites.append([idx,t,step,f'{pc:04X}',f'{a:04X}',rs[0][5],f'{old:04X}',f'{new:04X}',old!=new])
                if old!=new:trans.append(allwrites[-1])
    write(out/'pointer_stores.csv',['record','tick','step','pc','address','width','old_RW6A','new_RW6A','changed'],allwrites)
    log.update(stats=dict(st),output_files_exact=9,watch_sha256=sha(b),scenario_sha256=sha((out/'scenario.csv').read_bytes()),pointer_stores=len(allwrites),pointer_changes=trans)
    (out/'result.json').write_text(json.dumps(log,indent=2)+'\n');print(json.dumps(log,indent=2))
if __name__=='__main__':main()
