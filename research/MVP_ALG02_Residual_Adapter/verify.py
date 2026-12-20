import json,sys,subprocess,tempfile,pathlib,zipfile,csv,io
from alg02 import analyze
p=pathlib.Path(sys.argv[1]);r=analyze(p)
# Independent CSV tail extraction and decoding without adapter parser.
with zipfile.ZipFile(p) as z:
    for run,expected in [('base',5289),('aba',5619)]:
        raw=z.read(run+'/trace.csv').decode().splitlines(); cols=raw[0].split(';'); last=dict(zip(cols,raw[-1].split(';')))
        assert int(last['44D8'])==expected and int(last['44CE'])==4445
        f=[line.split(';') for line in z.read(run+'/exchange.csv').decode().splitlines()[1:] if line.split(';')[1]=='5']
        assert len(f)==445 and all(int.from_bytes(bytes.fromhex(x[2])[-2:],'little')==int(x[5])==int(x[6]) for x in f)
    for kind, expected in [('table_read_f8c4',73),('filter_store_4528',5),('base_map_q8_8',73)]:
        records=[[line.split(';')[1:] for line in z.read(run+'/maps.csv').decode().splitlines()[1:] if line.split(';')[1]==kind] for run in ('base','aba')]
        n=0
        while n<min(map(len,records)) and records[0][-1-n]==records[1][-1-n]: n+=1
        assert n==expected==r['maps'][kind]['equal_payload_suffix']
    records=[[line.split(';') for line in z.read(run+'/exchange.csv').decode().splitlines()[1:] if line.split(';')[1]=='5'] for run in ('base','aba')]
    n=0
    for x,y in zip(*[reversed(f) for f in records]):
        if x[2][:6]!=y[2][:6] or int(y[5])-int(x[5])!=330: break
        n+=1
    assert n==23
    assert r['frames']['same_header_constant_delta_suffix']==23
    assert [k for k,v in r['final'].items() if v['base']!=v['aba']]==['44D8']
    assert r['cause']=='UNKNOWN'
print('PASS independent terminal values, map suffix, frame bytes and residual')
with tempfile.TemporaryDirectory() as d:
    bad=pathlib.Path(d)/'bad.zip'; bad.write_bytes(p.read_bytes()+b'X')
    try: analyze(bad)
    except ValueError: pass
    else: raise AssertionError('tampered archive accepted')
print('PASS altered archive rejected')
cmd=[sys.executable,str(pathlib.Path(__file__).with_name('alg02.py')),str(p)]
assert subprocess.check_output(cmd)==subprocess.check_output(cmd)
print('PASS deterministic CLI')
