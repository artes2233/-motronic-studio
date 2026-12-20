
import base64, hashlib, io, json, subprocess, zipfile
from pathlib import Path

import argparse
ap=argparse.ArgumentParser(description='Independent read-only ShareLog regression against the canonical M19 archive')
ap.add_argument('m19_zip',type=Path,help='Canonical Motronic_405_FullOnline_Four_Experiments_Archive_ADC6_Linux_v1.zip')
opt=ap.parse_args()
root=Path(__file__).resolve().parent
examples=root/'fixtures'
testsrc=(root/'sharelog_roundtrip_audit.cjs').read_text('utf-8')
p=opt.m19_zip
sha=lambda b:hashlib.sha256(b).hexdigest()
base=p.read_bytes()
h=sha(base)
assert h=='cfc732a94f54c9afc29bc2327e5031bbc5097d46a300f51ae168ce90226b6e19'
z=zipfile.ZipFile(io.BytesIO(base))
assert z.testzip() is None
html=z.read('START_RU.html').decode('utf-8')
assert sha(html.encode())=='55666f078ebce048ef2c8cd8379e493d358b707d64e664e9d23af4163cfbc0a8'
cases={
 'ARCHIVE_base.m405.json':'bda7a3be417483c415c9e0f4a39ab7a9305febbc27674a9574f84ac642dc3aed',
 'ARCHIVE_adc.m405.json':'4571b45971c351ecf576fd5e07ac6cfc819bf10a3ac1112790109db202551e20'
}
raw={}
for n,s in cases.items():
 b=(examples/n).read_bytes()
 assert sha(b)==s
 raw[n]=b
js=r"""
const fs=require('node:fs'), crypto=require('node:crypto');
const c=JSON.parse(fs.readFileSync(0,'utf8'));
const m={exports:{}};
new Function('require','module','exports',c.test)(require,m,m.exports);
const src=c.sources.map(x=>({...x,bytes:Buffer.from(x.base64,'base64'),json:JSON.parse(Buffer.from(x.base64,'base64').toString('utf8'))}));
m.exports.audit({html:c.html,harness:c.harness,sources:src,sourceZipSHA:c.sourceZipSHA}).then(
 x=>process.stdout.write(JSON.stringify(x))
).catch(e=>{console.error(e.stack);process.exitCode=1;});
"""
data={
 'test':testsrc,'html':html,'harness':z.read('experiment_test_dom.cjs').decode('utf-8'),
 'sourceZipSHA':h,
 'sources':[{'name':n,'base64':base64.b64encode(b).decode(),'expected_sha256':cases[n]} for n,b in raw.items()]
}
r=subprocess.run(['node','-e',js],input=json.dumps(data),capture_output=True,text=True,timeout=45)
if r.returncode: raise SystemExit(r.stderr)
receipt=json.loads(r.stdout)
receipt['node_version']=subprocess.check_output(['node','--version'],text=True).strip()
receipt['audit_source_sha256']=sha(testsrc.encode())
receipt['original_bytes_unchanged']=sha(p.read_bytes())==h and all(sha((examples/n).read_bytes())==s for n,s in cases.items())
assert receipt['original_bytes_unchanged']
print(json.dumps(receipt,ensure_ascii=False,indent=2))
