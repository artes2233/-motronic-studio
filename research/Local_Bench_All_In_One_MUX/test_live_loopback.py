"""Actual loopback live ADC request chain; intentionally not a browser test."""
import argparse,csv,hashlib,http.client,io,json,re,subprocess,sys
from pathlib import Path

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
                r=c.getresponse();data=r.read()
                return r.status,data
            finally:c.close()
        page=request('/')[1].decode()
        token=re.search(r'name="motronic-token" content="([^"]+)"',page).group(1)
        headers={'Origin':url[:-1],'Content-Type':'application/json','X-Bench-Token':token,
                 'Sec-Fetch-Site':'same-origin'}
        def call(path,obj,status=200):
            code,data=request('/api/live/'+path,obj,headers)
            assert code==status,data[:1000]
            return json.loads(data)
        adb=json.loads((here/'adc.json').read_text())
        call('start',adb,409)
        adb['steps']=[]
        initial=call('start',adb);sid=initial['session']
        assert initial['state']['model_cycle']==0 and initial['state']['adc'][0]['sample_raw10'] is None
        call('start',adb,409)
        def cmd(op,status=200,**extra):
            return call('command',dict(session=sid,op=op,**extra),status)
        call('command',dict(session='bogus',op='RUN',target=17000000),409)
        cmd('RUN',409,target=17000000,path='/tmp/else')
        cmd('FINISH',409)
        a=cmd('RUN',target=17000000)['state']
        assert 17000000<=a['model_cycle']<17000128 and a['adc'][0]['sample_raw10']==400
        paused=cmd('STATUS')['state']
        assert (paused['steps'],paused['model_cycle'])==(a['steps'],a['model_cycle'])
        cmd('STEP',409,target=16000000,channel=0,raw10=777)
        cmd('STEP',409,target=18000000,channel=8,raw10=777)
        q=cmd('STEP',target=18000000,channel=0,raw10=777)['state']
        assert (q['status'],q['pending'],q['applied'],q['sampled'],q['model_cycle'])==('QUEUED',1,0,0,a['model_cycle'])
        q=cmd('STEP',target=18000000,channel=0,raw10=900)['state']
        assert q['status']=='SLOT_CONFLICT' and q['pending']==1
        b=cmd('RUN',target=18550000)['state']
        assert (b['pending'],b['applied'],b['sampled'],b['adc'][0]['sample_raw10'])==(0,1,1,777)
        cmd('RUN',target=36000000)
        seal=cmd('FINISH')
        assert seal['status']=='sealed' and seal['state']['maf_457c_raw']==1665
        audit=list(csv.DictReader(io.StringIO(seal['audit_csv']),delimiter=';'))
        assert [r['event'] for r in audit]==['QUEUED','APPLIED','FIRST_ADC_SAMPLE']
        assert [int(r['actual_cycle']) for r in audit[1:]]==[18000000,18007430]
        sha=hashlib.sha256(seal['trace_csv'].encode('ascii')).hexdigest()
        assert sha==json.loads((here/'expected_demo.json').read_text())['trace_sha256']
        cmd('STATUS',409)
        print('HTTP live VM PASS: paused same state, queued ADC0=777 at 18M, APPLIED 18M, FIRST_ADC_SAMPLE 18007430, sealed final 457C=1665.')
        print('Trace SHA-256 equals accepted batch:',sha)
        return 0
    finally:
        p.terminate();p.wait(timeout=5);p.stdout.close()
if __name__=='__main__':raise SystemExit(main())
