"""Actual user HTTP action -> same JS download packing -> offline reviewer."""
import argparse,http.client,json
from pathlib import Path
import re,subprocess,sys,tempfile
H=Path(__file__).resolve().parent
def main():
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--rom',type=Path,required=True);ap.add_argument('--mask',type=Path,required=True)
    a=ap.parse_args()
    p=subprocess.Popen([sys.executable,'-I','-B',str(H/'serve.py'),'--port','0','--rom',str(a.rom),
                        '--mask',str(a.mask)],stdout=subprocess.PIPE,text=True)
    try:
        url=p.stdout.readline().strip();assert re.fullmatch(r'http://127\.0\.0\.1:\d+/',url)
        port=int(url.split(':')[2][:-1])
        def request(method,where,headers=None,obj=None):
            c=http.client.HTTPConnection('127.0.0.1',port,timeout=20)
            try:
                c.request(method,where,body=None if obj is None else json.dumps(obj),headers=headers or {})
                r=c.getresponse();return r.status,r.read()
            finally:c.close()
        status,page=request('GET','/')
        assert status==200 and b'id="save_share"' in page
        token=re.search(r'name="motronic-token" content="([^"]+)"',page.decode()).group(1)
        hdr={'Origin':url[:-1],'Content-Type':'application/json','X-Bench-Token':token,'Sec-Fetch-Site':'same-origin'}
        def post(where,x):
            s,b=request('POST',where,hdr,x)
            assert s==200,b[:1000]
            return json.loads(b)
        with tempfile.TemporaryDirectory(prefix='m405-share-test-') as tmp:
            d=Path(tmp)
            def exported(res,name):
                manifest=res['share_manifest']
                pack=subprocess.run(['node','-e',"const S=require('./share.js');let x=require('fs').readFileSync(0,'utf8');process.stdout.write(S.pack(JSON.parse(x)));"],
                    cwd=H,input=json.dumps(res),capture_output=True,text=True,check=True,timeout=5).stdout
                share=d/(name+'.m405.json');share.write_text(pack,encoding='utf-8')
                dest=d/name
                ok=subprocess.run([sys.executable,'-I','-B',str(H/'verify_share.py'),str(share),'--out',str(dest)],
                                  capture_output=True,text=True,check=True,timeout=5)
                assert (dest/'trace.csv').read_text()==res['trace_csv']
                assert json.loads((dest/'manifest.json').read_text())==manifest
                print(ok.stdout.splitlines()[1])
                return share
            cfg=json.loads((H/'adc.json').read_text());cfg['steps']=[];cfg['rpm_nominal']=3200
            b=post('/api/run',cfg)
            assert b['final_trace']['4472']=='12800'
            assert b['share_manifest']['config']['rpm_nominal']==3200 and b['share_manifest']['manual_commands']==[]
            exported(b,'batch')
            cfg['rpm_nominal']=2000
            live=post('/api/live/start',cfg)
            sid=live['session']
            def cmd(op,**extra):return post('/api/live/command',dict(op=op,session=sid,**extra))
            cmd('RUN',target=17000000);cmd('STEP',target=18000000,channel=0,raw10=777)
            cmd('RUN',target=36000000);seal=cmd('FINISH')
            assert seal['state']['maf_457c_raw']==1665
            m=seal['share_manifest'];assert m['config']==cfg
            commands=m['manual_commands']
            assert [x['op'] for x in commands]==['STATUS','RUN','STEP','RUN','FINISH']
            assert commands[2]['args']=={'target':18000000,'channel':0,'raw10':777}
            share=exported(seal,'paused')
            assert re.search(r'FIRST_ADC_SAMPLE;\d+;\d+;18000000;18007430;0;777;777;',seal['audit_csv'])
            pack=json.loads(share.read_text());pack['files']['trace.csv']+='x'
            share.write_text(json.dumps(pack))
            no=subprocess.run([sys.executable,'-I','-B',str(H/'verify_share.py'),str(share),'--out',str(d/'bad')],
                capture_output=True,text=True,timeout=5)
            assert no.returncode and not (d/'bad').exists()
            print('HTTP -> VM -> actual Download pack -> offline verify/extract: PASS; modified payload rejected.')
        return 0
    finally:
        p.terminate();p.wait(timeout=5);p.stdout.close()
if __name__=='__main__':raise SystemExit(main())
