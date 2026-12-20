"""Real loopback HTTP + one bounded stock VM run, not a browser render test."""
import argparse
import hashlib
import http.client
import json
from pathlib import Path
import re
import subprocess
import sys
import time

here=Path(__file__).resolve().parent
def main():
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--rom',required=True,type=Path);ap.add_argument('--mask',required=True,type=Path)
    a=ap.parse_args()
    p=subprocess.Popen([sys.executable,'-I','-B',str(here/'serve.py'),'--port','0','--rom',str(a.rom),
         '--mask',str(a.mask)],stdout=subprocess.PIPE,text=True)
    try:
        url=p.stdout.readline().strip()
        assert re.fullmatch(r'http://127\.0\.0\.1:\d+/',url),url
        hp=url[7:-1];port=int(hp.split(':')[1]);origin=url[:-1]
        def request(method,path,headers=None,body=None):
            c=http.client.HTTPConnection('127.0.0.1',port,timeout=20)
            try:
                c.request(method,path,body=body,headers=headers or {})
                r=c.getresponse()
                return r.status,r.read(),dict(r.getheaders())
            finally:c.close()
        s,b,h=request('GET','/')
        assert s==200 and 'frame-ancestors' in h['Content-Security-Policy'],(s,h)
        page=b.decode()
        assert 'Запустить модель' in page and 'nonce=' in page
        tok=re.search(r'name="motronic-token" content="([^"]+)"',page).group(1)
        good={'Content-Type':'application/json','Origin':origin,'X-Bench-Token':tok,'Sec-Fetch-Site':'same-origin'}
        assert request('GET','/anything')[0]==404
        assert request('GET','/',{'Host':'evil.test'})[0]==403
        assert request('GET','/serve.py')[0]==404
        assert request('POST','/api/run',dict(good,Origin='https://bad.example'),b'{}')[0]==403
        assert request('POST','/api/run',{**good,'X-Bench-Token':'wrong'},b'{}')[0]==403
        assert request('POST','/api/run',{**good,'Sec-Fetch-Site':'cross-site'},b'{}')[0]==403
        assert request('POST','/api/run',good,b'{"dupe":1,"dupe":2}')[0]==400
        config=json.loads((here/'adc.json').read_text())
        assert request('POST','/api/run',good,json.dumps(dict(config,rom='/tmp/other')))[0]==400
        assert request('POST','/api/run',good,b'x'*16385)[0]==413
        t=time.monotonic()
        s,b,_=request('POST','/api/run',good,json.dumps(config))
        assert s==200,b[:500]
        res=json.loads(b);expected=json.loads((here/'expected_demo.json').read_text())
        assert res['summary']==expected['summary']
        assert res['scenario_sha256']==expected['scenario_sha256']
        assert res['trace_sha256']==expected['trace_sha256']==hashlib.sha256(res['trace_csv'].encode('ascii')).hexdigest()
        assert len(res['trace_csv'].splitlines())==2251
        assert res['final_trace']['4472']=='8000' and res['final_trace']['457C']=='1665'
        print('Actual loopback VM request PASS:',res['summary'])
        print('Byte-identical trace SHA-256:',res['trace_sha256'],
              f'({time.monotonic()-t:.3f}s including request)')
        return 0
    finally:
        p.terminate();p.wait(timeout=5);p.stdout.close()
if __name__=='__main__':raise SystemExit(main())
