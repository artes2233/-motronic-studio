"""Normal UI loopback API, exact immutable public archives and stock controls.
No private image, patch/firmware edit, external serial or authorization input."""
import hashlib,json,os,pathlib,re,subprocess,sys,tempfile,time,urllib.request,urllib.parse,urllib.error

def sha(p): return hashlib.sha256(p.read_bytes()).hexdigest()
early,late,old,modern=map(pathlib.Path,sys.argv[1:])
assert [sha(p) for p in (early,late,old,modern)]==[
'd13b0e7bcdae56a0f5c18e19eb80624a32958d0dd4d1de5ad80ea5acd634efd3',
'31b3e1ecc69f2d3bf84f34e9c116440b125f85a58c51a738f91896edb1c408d6',
'c02ae83ed77a1f896307edce297d445ae7ae023e96bc4a4da0a0036840e02193',
'72301f00ce698c4cada0cfe596b417c91c37dc6aff6c468c809a18ebe475c918']
# These bounds are evidence of program-family similarity, not a code
# semantics/control-flow claim about the excluded metadata/data windows.
a=early.read_bytes();z=late.read_bytes()
for p in (modern,old):
    v=p.read_bytes();diff=[i for i,(x,y) in enumerate(zip(a,v)) if x!=y]
    assert all(0x1f00<=i<0x2000 or 0x42ae<=i<0x6000 for i in diff)
    print("early ordinary family byte comparison",p.name, "different",len(diff),flush=True)
outside=[i for i in range(len(a)) if not (0x1f00<=i<0x2000 or 0x42ae<=i<0x6000)]
assert sum(a[i]!=z[i] for i in outside)==23002
with tempfile.TemporaryDirectory() as projects:
    env=dict(os.environ,MOTRONIC_PORTS='none',MOTRONIC_PROJECTS=projects,MOTRONIC_FAST='1')
    server=subprocess.Popen(['dotnet','studio/app/Headless/bin/Release/net8.0/MotronicApp.Headless.dll'],stdout=subprocess.PIPE,stderr=subprocess.STDOUT,text=True,env=env)
    try:
        url=server.stdout.readline().strip();assert url.startswith('http://127.0.0.1:'),url
        page=urllib.request.urlopen(url+'/',timeout=10).read().decode()
        key=re.search(r'<meta name="studio-key" content="([A-F0-9]+)">',page,re.I).group(1)
        def api(path,body=None,method=None):
            req=urllib.request.Request(url+'/api/'+path,data=body,headers={'X-Key':key,'Content-Type':'application/octet-stream'},method=method)
            try:
                return json.load(urllib.request.urlopen(req,timeout=30))
            except urllib.error.HTTPError as e:
                raise RuntimeError(str(e.code)+' '+e.read().decode())
        def post(path,body=b''):return api(path,body,'POST')
        def open_file(p,id,hw,sw,bench):
            name=p.name
            b=post('open?name='+urllib.parse.quote(name),p.read_bytes());assert b['block']==id,b
            st=api('state');assert st['file']['source']==name and st['file']['block']['id']==id and st['file']['block']['bench']==bench
            passport=api('passport');assert passport['hw']==hw and passport['sw']==sw and passport['sumsBad']==0,passport
            return st
        def wait(pred,timeout=90):
            end=time.monotonic()+timeout
            while time.monotonic()<end:
                st=api('state');assert not st['error'],st['error']
                if st.get('frame') and pred(st['frame']):return st
                time.sleep(.15)
            raise AssertionError("runtime timeout "+str(api('state')))
        def control(what,value):
            data=json.dumps({'what':what,'value':value}).encode()
            req=urllib.request.Request(url+'/api/control',data=data,headers={'X-Key':key,'Content-Type':'application/json'},method='POST')
            return json.load(urllib.request.urlopen(req,timeout=30))
        # Exact identity and no source fallback.
        for p,id,hw,sw,litres in [(early,'m17_277_7982','0261203277','1267357982',1.8),(old,'m17_276','0261203276','1267357914',1.6),(modern,'m17_276','0261203276','1267357981',1.6)]:
            before=sha(p);s=open_file(p,id,hw,sw,True);assert s['file']['engine']==litres and s['source']=='none'
            assert not s['file']['block']['diag'] and not s['file']['block']['carBauds']
            start=post('ecu/start?coolant=85&baud=0')
            assert start['source']=='virtual' and start['file']['source']==p.name and start['file']['block']['id']==id
            owner=start['run'];assert owner
            first=wait(lambda f:f['rpm']>600 and not f['start']);assert first['run']==owner
            idle=wait(lambda f:f['t']>=first['frame']['t']+15)['frame']
            assert 600<idle['rpm']<1250 and 13<idle['wide']<16.5 and idle['ecuRpm']>500 and idle['resets']==0,idle
            assert len(idle['cells'])==512 and idle['uses'] and int(idle['uses'],16)!=0,idle
            control('pedal',30);control('load',35)
            loaded=wait(lambda f:f['t']>=idle['t']+10 and f['rpm']>1200)
            f=loaded['frame'];assert loaded['run']==owner and f['ecuRpm']>1000 and f['resets']==0 and 10<f['wide']<20,f
            print(id,sw,"start",first['frame']['rpm'],"idle",idle['rpm'],idle['ecuRpm'],"AFR",idle['wide'],"load",f['rpm'],f['ecuRpm'],"AFR",f['wide'],"resets",f['resets'],"tracking native cells",len(idle['cells']),flush=True)
            control('pedal',0);control('load',0)
            s=post('ecu/stop');assert s['source']=='none' and s['frame'] is None
            assert sha(p)==before
        open_file(late,'m17_277b','0261203277','1267358592',False)
        try:post('ecu/start?coolant=85&baud=0');raise AssertionError("late 277 unexpectedly started")
        except RuntimeError as e:assert '400' in str(e) and 'стенда' in str(e),e
        assert api('state')['source']=='none'
        print('PASS exact public early 277 normal runtime (read-only reference), 276 controls; late 277 unavailable unchanged',flush=True)
    finally:
        server.terminate();server.wait(timeout=15)
