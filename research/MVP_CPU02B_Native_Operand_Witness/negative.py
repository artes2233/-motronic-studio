"""Negative tests against separate scratch copies; never edit originals."""
import sys,tempfile,shutil,contextlib,io
from pathlib import Path
from verify import analyze
arc,rom,source=map(Path,sys.argv[1:4]); source=source.resolve()
def reject(name,change):
    with tempfile.TemporaryDirectory() as t:
        p=Path(t);out=p/'out'
        for run in ('base','aba'):
            (out/run).mkdir(parents=True)
            for f in (source/run).iterdir():(out/run/f.name).symlink_to(f)
        change(out)
        try:
            with contextlib.redirect_stdout(io.StringIO()):analyze(arc,rom,out,p/'result')
        except ValueError as e:print(name, 'PASS rejected:',e);return
        raise RuntimeError(name+' unexpectedly accepted')
def replace(p,fn):
    data=p.read_bytes();p.unlink();p.write_bytes(fn(data))
reject('modified actual operand',lambda p:replace(p/'aba'/'operands.csv',lambda b:b.replace(b'W2:44d8:15f3',b'W2:44d8:15f2',1)))
reject('cross-run suffix',lambda p:replace(p/'base'/'operands.csv',lambda b:(source/'aba'/'operands.csv').read_bytes()))
reject('cross-run prefix',lambda p:replace(p/'base'/'operand_prefix.csv',lambda b:(source/'aba'/'operand_prefix.csv').read_bytes()))
reject('corrupt CSV',lambda p:replace(p/'base'/'operands.csv',lambda b:b+b'\x00'))
reject('modified stock trace',lambda p:replace(p/'aba'/'trace.csv',lambda b:b+b'\n'))
reject('duplicate native step',lambda p:replace(p/'base'/'operands.csv',lambda b:b.splitlines(keepends=True)[0]+b.splitlines(keepends=True)[1]+b.splitlines(keepends=True)[1]+b''.join(b.splitlines(keepends=True)[2:])))
