import hashlib,json,zipfile,sys
from pathlib import Path
H=lambda b:hashlib.sha256(b).hexdigest()
ROOT=Path(__file__).resolve().parent
pins={'mvp':'500f7b7acfc50fabc7f4dc3598d88916b7b283607549f53f3689fd10f55dff30','win':'10b0eb1e6cde86ce61bca237fd8e26301cbdc90a3cec8e9836072940e065f3b2','receipt':'96c5567e7559b3ab945397ac2d1d35b38c238a5554a9b896213967d92ed6981e'}
def load(p,key):
 b=Path(p).read_bytes(); assert H(b)==pins[key]; z=zipfile.ZipFile(p); assert z.testzip() is None
 names=[n for n in z.namelist() if not n.endswith('/')]; assert len(names)==len(set(names)); return z
m,w,r=[load(p,k) for p,k in zip(sys.argv[1:],pins)]
for z,prefix in [(m,''),(w,'WinScenario64/'),(r,'')]:
 lines=z.read(prefix+'SHA256SUMS').decode().splitlines()
 for l in lines:
  h,n=l.split(maxsplit=1); n=n.removeprefix('./'); assert H(z.read(prefix+n))==h,(n,h)
 print('PASS manifest',len(lines))
assert r.read('core.js')==w.read('WinScenario64/core.js')==(ROOT/'core.js').read_bytes()==(ROOT/'accepted_core.js').read_bytes()
a=json.loads(m.read('audit.json')); assert a['linux_runner_sha256']=='324a105ae7320b512f907c0554addbe0fce00b3b98e45fb259d467cf6aff3445'
p={'schema':'motronic405-mvp02-archive-profile/v1','archive_sha256':pins['mvp'],'inputs_sha256':{k:a[v] for k,v in [('rom','rom_sha256'),('mask','mask_sha256'),('runner','linux_runner_sha256')]},'runs':{}}
for run in ['base','aba']:
 paths={'config.json':run+'.config.json','scenario.csv':run+'.csv'}|{n.split('/')[-1]:n for n in m.namelist() if n.startswith(run+'/') and not n.endswith('/')}
 files={k:m.read(v).decode('ascii') for k,v in paths.items()}
 desc={k:{'sha256':H(v.encode()),'bytes':len(v.encode()),'source_member':paths[k]} for k,v in files.items()}
 p['runs'][run]=desc
 o={'schema':'motronic405-mvp02-archive/v1','archive_sha256':pins['mvp'],'run':run,'inputs_sha256':p['inputs_sha256'],'files':files}
 (ROOT/'examples'/('MVP02_'+run+'.m405.json')).write_text(json.dumps(o,ensure_ascii=True,separators=(',',':'))+'\n')
 (ROOT/'examples'/(run+'.config.json')).write_text(files['config.json'])
 print(run,len(files),'members',desc['trace.csv']['sha256'])
(ROOT/'profile.json').write_text(json.dumps(p,indent=2)+'\n')
(ROOT/'profile.js').write_text('const MVP02_PROFILE = '+json.dumps(p,separators=(',',':'))+';\nif(typeof module===\'object\'&&module.exports)module.exports=MVP02_PROFILE;\n')
(ROOT/'INPUTS.json').write_text(json.dumps(pins,indent=2)+'\n')
html=(ROOT/'head.html').read_text()+'\n'+''.join('<script>\n'+(ROOT/n).read_text().rstrip()+'\n</script>\n' for n in ['core.js','receipt.js','profile.js','mvp02.js','ui.js'])+'</html>\n'
(ROOT/'START_RU.html').write_text(html)
