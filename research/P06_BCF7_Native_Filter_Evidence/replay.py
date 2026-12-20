#!/usr/bin/env python3
"""Offline reproduction; source pins, exact ROMs, new directory, no transport."""
import hashlib, json, pathlib, sqlite3, subprocess, sys
from verify_native import check
P=pathlib.Path(__file__).resolve().parent
pins=json.loads((P/'source_pins.json').read_text())
def sha(f):
    h=hashlib.sha256()
    with f.open('rb') as r:
        for b in iter(lambda:r.read(1048576),b''): h.update(b)
    return h.hexdigest()
def run(args,**kw):
    return subprocess.run([str(x) for x in args],check=True,timeout=120,**kw)
def main():
    if len(sys.argv)!=4: raise SystemExit(__doc__+"\nUsage: replay.py KB44.sqlite TRACER.zip NEW_DIR")
    db,tracer,dst=map(lambda s:pathlib.Path(s).resolve(),sys.argv[1:])
    assert sha(db)==pins['KB44_db_sha256']
    assert sha(tracer)==pins['tracer_archive_sha256']
    for n,h in pins['compilation_sources'].items(): assert sha(P/n)==h,n
    dst.mkdir(parents=True,exist_ok=False)
    with sqlite3.connect(db.as_uri()+'?mode=ro&immutable=1',uri=True) as c:
        for name,i in [('B20',14),('B25',15),('CFAF',16),('mask',6)]:
            raw=c.execute("SELECT content FROM sources WHERE id=?",(i,)).fetchone()[0]
            assert hashlib.sha256(raw).hexdigest()==pins['ROM_sha256'][name],name
            (dst/(name+'.bin')).write_bytes(raw)
    iso=dst/'verify_bcf7';native=dst/'trace_filter'
    for src,exe in [('verify_bcf7.cpp',iso),('trace_filter.cpp',native)]:
        run(['g++','-O2','-std=c++17','-fwrapv','-I',P,P/src,'-o',exe])
    for base in ['EA00','EAFE']:
        for v in ['B20','B25','CFAF']:
            r=run([iso,dst/(v+'.bin'),dst/'mask.bin',base],capture_output=True)
            n=f'isolated_{v}_{base}.log';(dst/n).write_bytes(r.stdout)
            assert r.stdout==(P/n).read_bytes(),n
    expected=json.loads((P/'native_output_hashes.json').read_text())
    for v in ['B20','B25','CFAF']:
        d=dst/('verified_'+v);d.mkdir()
        r=run([native,dst/(v+'.bin'),dst/'mask.bin',P/'scenario.csv',d,'48000000'],input=(P/'commands.txt').read_bytes(),capture_output=True)
        (d/'receipts.jsonl').write_bytes(r.stdout);(d/'worker.log').write_bytes(r.stderr)
        for n,h in expected[v].items():assert sha(d/n)==h,(v,n)
    check(tracer,dst,dst)
    for n in ['native_result.json','native_witnesses.csv']:
        assert (dst/n).read_bytes()==(P/n).read_bytes(),n
    assert sha(db)==pins['KB44_db_sha256']
    print('P06 BCF7 replay PASS')
if __name__=='__main__':main()
