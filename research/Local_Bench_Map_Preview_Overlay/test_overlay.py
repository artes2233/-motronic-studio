"""Optional full localhost GET verification; does not start a VM worker."""
import argparse
import hashlib
import http.client
import json
from pathlib import Path
import re
import sqlite3
import subprocess
import sys
import tempfile
from apply_overlay import apply,MAP_HASH

def main():
    p=argparse.ArgumentParser(description=__doc__)
    for k in ('base','rom','mask','kb'):p.add_argument('--'+k,type=Path,required=True)
    a=p.parse_args()
    data=json.loads(Path(__file__).with_name('map_preview.json').read_bytes())
    digest=hashlib.sha256(a.kb.read_bytes()).hexdigest()
    assert digest==data['kb42_sqlite_sha256']
    con=sqlite3.connect(a.kb.resolve().as_uri()+'?mode=ro&immutable=1',uri=True)
    for v in data['variants'].values():
        name,h,rom=con.execute('SELECT name,sha256,content FROM sources WHERE id=?',(v['source_id'],)).fetchone()
        assert (name,h)==(v['source_name'],v['rom_sha256']) and h==hashlib.sha256(rom).hexdigest()
        for m in v['map_previews']:
            b=m['body_file'];raw=bytes(m['cells_raw_u8'])
            assert rom[b:b+len(raw)]==raw
            for ax in m['axes']:
                z=ax['header_file'];n=len(ax['knots_raw_u8'])
                dif=rom[z+2:z+n+2];start=256-sum(dif)
                assert rom[z:z+2]==bytes((ax['register_raw_u8'],n))
                assert [start+sum(dif[:i]) for i in range(n)]==ax['knots_raw_u8']
    con.close()
    print('42 bodies and their axis registers/counts/order checked byte-for-byte against three accepted ROM sources in KB42.')
    with tempfile.TemporaryDirectory() as d:
        out=Path(d)/'maps';apply(a.base,out)
        try:apply(a.base,out)
        except FileExistsError:pass
        else:raise AssertionError('overlay overwrote existing directory')
        proc=subprocess.Popen([sys.executable,'-I','-B',str(out/'serve.py'),'--rom',str(a.rom),
               '--mask',str(a.mask),'--port','0'],stdout=subprocess.PIPE,text=True)
        try:
            url=proc.stdout.readline().strip()
            assert re.fullmatch(r'http://127\.0\.0\.1:\d+/',url),url
            port=int(url.split(':')[2][:-1])
            def request(method,path,headers=None):
                c=http.client.HTTPConnection('127.0.0.1',port,timeout=4)
                try:
                    c.request(method,path,headers=headers or {})
                    r=c.getresponse();return r.status,r.read()
                finally:c.close()
            status,html=request('GET','/')
            assert status==200 and b'id="map_table"' in html and b'id="run"' in html and b'id="live_run"' in html
            status,raw=request('GET','/api/maps')
            assert status==200 and hashlib.sha256(raw).hexdigest()==MAP_HASH
            assert raw==(Path(__file__).parent/'map_preview.json').read_bytes()
            assert request('POST','/api/maps')[0]==404
            assert request('GET','/api/maps',{'Host':'example.invalid'})[0]==403
            assert request('GET','/map_preview.json')[0]==404
        finally:proc.terminate();proc.wait(timeout=5);proc.stdout.close()
    print('Actual localhost GET served exact pinned JSON. Maps add no POST; batch/live buttons retained. No VM spawned.')
if __name__=='__main__':main()
