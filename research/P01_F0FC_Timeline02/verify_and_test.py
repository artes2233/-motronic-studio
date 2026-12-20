import hashlib, pathlib, tempfile, zipfile, subprocess, sys, json, csv, io
PIN='1e0e668eefa621e49e0ca713a1da5207a9176ad737fcb0a6384ee7fb34031c2e'
SOURCE='9ad266ab941323aa821cc6903dc82a71907e6ec552712144b4b024675c9fc18a'
sha=lambda b:hashlib.sha256(b).hexdigest()
p=pathlib.Path(sys.argv[1]); assert sha(p.read_bytes())==PIN
with zipfile.ZipFile(p) as z:
    data=z.read('generated/source.json'); html=z.read('generated/START_RU.html'); csvb=z.read('generated/natural_calls.csv')
assert sha(data)==SOURCE
r=json.loads(data); c=list(csv.DictReader(io.StringIO(csvb.decode()),delimiter=';'))
assert r['rows']==c and len(c)==133
assert all(int(a['lookup_tick'])<int(b['lookup_tick']) for a,b in zip(c,c[1:]))
assert not set(int(x['lookup_tick']) for x in c)&set(int(x['product_tick']) for x in c)
print('PIN tracker',PIN,flush=True); print('PIN source',SOURCE,flush=True);print('CSV',sha(csvb),flush=True)
print('Python: exact rows 133, unique lookup ticks, no lookup/product overlap, range',c[0]['lookup_tick'],c[-1]['lookup_tick'],flush=True)
with tempfile.TemporaryDirectory() as td:
    f=pathlib.Path(td);(f/'source.json').write_bytes(data);(f/'START_RU.html').write_bytes(html)
    subprocess.run(['node',str(pathlib.Path(__file__).with_name('test.cjs')),str(f/'source.json'),str(f/'START_RU.html')],check=True)
