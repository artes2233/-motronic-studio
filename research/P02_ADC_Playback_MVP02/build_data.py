import csv,hashlib,io,json,pathlib,sys,zipfile
ROOT=pathlib.Path(__file__).resolve().parent
EXPECTED='500f7b7acfc50fabc7f4dc3598d88916b7b283607549f53f3689fd10f55dff30'
def sha(b):return hashlib.sha256(b).hexdigest()
def need(x,msg):
    if not x:raise ValueError(msg)
archive=pathlib.Path(sys.argv[1]).read_bytes();need(sha(archive)==EXPECTED,'archive SHA')
with zipfile.ZipFile(io.BytesIO(archive)) as z:
    need(z.testzip() is None,'CRC'); files=[i.filename for i in z.infolist() if not i.is_dir()];need(len(files)==len(set(files)),'duplicate members')
    manifest={}
    for line in z.read('SHA256SUMS').decode().splitlines():
        digest,name=line.split(None,1);name=name.strip().removeprefix('./');need(name not in manifest,'duplicate manifest');manifest[name]=digest
    need(set(manifest)==set(files)-{'SHA256SUMS'} and len(manifest)==30,'manifest coverage')
    for name,d in manifest.items():need(sha(z.read(name))==d,name+' SHA')
    audit=json.loads(z.read('audit.json'));runs={}
    for run in ('base','aba'):
        tape=run+'.csv';adc=run+'/adc_conversions.csv'; requests=[[] for _ in range(8)];samples=[[] for _ in range(8)]
        for rownum,(t,kind,ch,raw) in enumerate(csv.reader(io.StringIO(z.read(tape).decode()),delimiter=';'),1):
            if kind=='ADC':
                t,ch,raw=int(t),int(ch),int(raw);need(0<=ch<8 and 0<=raw<=1023,'request range');r=requests[ch];need(not r or t>r[-1][0],'request order');r.append([t,raw,rownum])
        need(all(r and r[0][0]==0 for r in requests),'initial requests')
        end=int(audit[run+'_summary']['model_cycles']);last=-1
        for rownum,row in enumerate(csv.DictReader(io.StringIO(z.read(adc).decode()),delimiter=';'),1):
            t,cmd,sel,raw=map(int,(row['cycle'],row['command'],row['selector'],row['raw10']));ch=cmd&7;need(last<t<=end and 8<=cmd<=15 and 0<=raw<=1023,'sample range/order');last=t
            samples[ch].append([t,raw,row['pc'],cmd,sel,rownum])
        need(sum(map(len,samples))==9435,'sample count')
        runs[run]={'run':run,'endTick':end,'tapeSha':manifest[tape],'adcSha':manifest[adc],'traceSha':manifest[run+'/trace.csv'],'requests':requests,'samples':samples}
    data={'schema':'motronic-p02-adc-playback-v1','sourceSha':EXPECTED,'romSha':audit['rom_sha256'],'maskSha':audit['mask_sha256'],'runnerSha':audit['linux_runner_sha256'],'runs':runs}
    b=(json.dumps(data,separators=(',',':'),sort_keys=True)+'\n').encode();(ROOT/'dist'/'adc-fixture.json').write_bytes(b);(ROOT/'src'/'pin.ts').write_text('export const DATA_SHA = '+json.dumps(sha(b))+';\n');print('CRC, 30/30 member SHA PASS; fixture SHA',sha(b))
