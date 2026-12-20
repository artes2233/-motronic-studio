"""Two isolated live MUX HTTP sessions on unchanged B25 stock VM."""
import argparse,csv,hashlib,http.client,io,json
from pathlib import Path
import re,subprocess,sys

here=Path(__file__).resolve().parent
def main():
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--rom',required=True,type=Path);ap.add_argument('--mask',required=True,type=Path)
    x=ap.parse_args()
    p=subprocess.Popen([sys.executable,'-I','-B',str(here/'serve.py'),'--port','0','--rom',str(x.rom),
                        '--mask',str(x.mask)],stdout=subprocess.PIPE,text=True)
    try:
        url=p.stdout.readline().strip()
        assert re.fullmatch(r'http://127\.0\.0\.1:\d+/',url),url
        port=int(url.split(':')[2][:-1])
        def request(path,obj=None,headers=None):
            c=http.client.HTTPConnection('127.0.0.1',port,timeout=20)
            try:
                c.request('GET' if obj is None else 'POST',path,
                          body=None if obj is None else json.dumps(obj),headers=headers or {})
                r=c.getresponse();return r.status,r.read()
            finally:c.close()
        s,doc=request('/')
        assert s==200 and b'id="map_table"' in doc and b'id="run"' in doc
        s,body=request('/api/maps')
        assert s==200 and hashlib.sha256(body).hexdigest()=='33d5e0336e09dcdf054d610a1a76056e139456d42fd2c5ebc7aed6620e1cd3b5'
        token=re.search(r'name="motronic-token" content="([^"]+)"',doc.decode()).group(1)
        hdr={'Origin':url[:-1],'Content-Type':'application/json','X-Bench-Token':token,
             'Sec-Fetch-Site':'same-origin'}
        def call(path,obj,status=200):
            code,data=request('/api/live/'+path,obj,hdr)
            assert code==status,data[:1000]
            return json.loads(data)
        cfg=json.loads((here/'adc.json').read_text());cfg['steps']=[]
        expected=json.loads((here/'mux_expected.json').read_text())
        adc=call('start',cfg)
        call('command',dict(session=adc['session'],op='MUXSTEP',target=1000000,channel=0,raw10=777),409)
        call('command',dict(session=adc['session'],op='CANCEL'))
        for slot,value in ((0,641),(1,701)):
            start=call('mux/start',cfg)
            assert start['profile']=='mux' and start['state']['mux_model'] is True
            assert [a['external_raw10'] for a in start['state']['mux'][:2]]==[840,852]
            sid=start['session']
            def cmd(op,status=200,**kw):return call('command',dict(session=sid,op=op,**kw),status)
            cmd('STEP',409,target=18000000,channel=0,raw10=777)
            pre=cmd('RUN',target=17000000)
            assert pre['state']['xram_raw']['463C']==210 and pre['state']['xram_raw']['463D']==213
            cmd('MUXSTEP',409,target=18000000,channel=2,raw10=value)
            cmd('MUXSTEP',409,target=17000000,channel=slot,raw10=value)
            q=cmd('MUXSTEP',target=18000000,channel=slot,raw10=value)['state']
            assert (q['pending'],q['applied'],q['sampled'])==(1,0,0)
            r=cmd('RUN',target=19500000)['state']
            rows=r['mux'];assert rows[slot]['external_raw10']==rows[slot]['sample_raw10']==value
            assert rows[1-slot]['external_raw10']==rows[1-slot]['sample_raw10']==[840,852][1-slot]
            assert [r['xram_raw']['463C'],r['xram_raw']['463D']]==([160,213] if slot==0 else [210,175])
            cmd('RUN',target=36000000)
            done=cmd('FINISH')
            assert done['status']=='sealed'
            assert all(k in done['summary'] for k in ('resets=0','ROM_check=PASS'))
            w,=done['mux_witness']
            assert (w['slot'],w['applied_cycle'],w['first_sample_raw10'])==(slot,18000000,value)
            gold=expected[str(slot)]
            assert w['first_sample_cycle']==gold['first_sample_cycle']
            assert w['matching_publication_cycle']==gold['matching_publication_cycle']
            assert w['matching_publication_raw8']==value>>2
            sha=hashlib.sha256(done['trace_csv'].encode('ascii')).hexdigest()
            assert sha==gold['trace_sha256'],(sha,gold)
            print('MUX',slot, 'sample',w['first_sample_cycle'],'publication',w['matching_publication_cycle'],
                  'bytes',r['xram_raw']['463C'],r['xram_raw']['463D'],'trace exact',sha)
        return 0
    finally:
        p.terminate();p.wait(timeout=5);p.stdout.close()
if __name__=='__main__':raise SystemExit(main())
