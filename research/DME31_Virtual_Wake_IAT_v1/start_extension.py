#!/usr/bin/env python3
"""Isolated virtual Bosch 405: time-based digital wake and named IAT/ECT comparisons."""
from pathlib import Path
from tempfile import TemporaryDirectory
import argparse,hashlib,json,os,subprocess,sys,zipfile
REF='4f326ef067274db1a555c48f25909b91d5094bf04fda5893125308eda9ae9399'
PRG='e92eeb2b994374e2b6621f5ae73211724488f38ccac21206eea9a2353e5ee47b'
ROOT=Path(__file__).resolve().parent
def need(v,label):
    if not v:raise ValueError(label)
def dig(b):return hashlib.sha256(b).hexdigest()
def pin(f,s,maximum):
    need(f.is_file() and 0<f.stat().st_size<=maximum,'INPUT_FILE '+f.name)
    b=f.read_bytes();need(dig(b)==s,'EXACT_INPUT_SHA '+f.name);return b
def main():
    a=argparse.ArgumentParser(description=__doc__)
    a.add_argument('--reference',type=Path,required=True);a.add_argument('--prg',type=Path,required=True)
    a.add_argument('--out',type=Path,required=True);a.add_argument('--scope',choices=('all','iat','wake'),default='all')
    x=a.parse_args();ref=x.reference.resolve();prg=x.prg.resolve();out=x.out.resolve()
    pin(ref,REF,500_000);raw=pin(prg,PRG,150_000);need(not out.exists(),'OUTPUT_MUST_BE_NEW')
    manifest=json.loads((ROOT/'runtime/source_manifest.json').read_bytes())
    names=('ecu.cpp','core58.inc','board.inc','normal_profile.py','normal_dme31.json','dme31.py','drive.py','7951.bin','mask.bin')
    allow={'run_dme31_vm30_seven.py','run_dme31_virtual.py','run_dme31_iat.py','wake_probe.py','run_dme31_fixed_wake_idle.py','run_dme31_fixed_wake_release.py'}
    need(set(manifest)==allow,'USE_ONLY_PACKAGED_MODEL_SOURCES')
    out.mkdir(mode=0o700)
    actual=[]
    with TemporaryDirectory(prefix='dme31-wake-iat-test-') as w, zipfile.ZipFile(ref) as z:
        d=Path(w);need(len(z.namelist())==len(set(z.namelist()))==37 and z.testzip() is None,'BASE_ARCHIVE_CRC')
        sums=dict((n.removeprefix('./'),s) for s,n in (l.split(maxsplit=1) for l in z.read('SHA256SUMS').decode().splitlines() if l.strip()))
        for n in names:
            b=z.read(n);need(dig(b)==sums[n],'BASE_MEMBER_SHA '+n);(d/n).write_bytes(b)
        (d/'DME31.prg').write_bytes(raw)
        for n,s in manifest.items():(d/n).write_bytes(pin(ROOT/'runtime'/n,s,60_000))
        env={'LC_ALL':'C','PATH':os.getenv('PATH',os.defpath)}
        def run(script,*files):
            subprocess.run([sys.executable,'-B',str(d/script),*map(str,files)],cwd=d,env=env,check=True,timeout=110)
        if x.scope in ('all','iat'):
            run('run_dme31_iat.py',out/'iat')
            j=out/'iat/receipt.json'
            need(json.loads(j.read_bytes())['status']=='PASS_NATIVE_IAT_ECT_SEPARATE_VIRTUAL_INPUTS','IAT_GATE')
            actual.append(j)
        if x.scope in ('all','wake'):
            run('wake_probe.py',out/'wake_baseline')
            b=out/'wake_baseline/trace_baseline'
            run('run_dme31_fixed_wake_release.py',out/'wake_virtual_release',b)
            run('run_dme31_fixed_wake_idle.py',out/'wake_virtual_idle',b)
            for n,s in [('wake_virtual_release','FIRST_VIRTUAL_WAKE_GAP_PRESERVED'),
                        ('wake_virtual_idle','PASS_FIXED_TIME_INDEPENDENT_VIRTUAL_WAKE')]:
                j=out/n/'receipt.json';need(json.loads(j.read_bytes())['status']==s,'WAKE_SCOPE '+n);actual.append(j)
        need(dig(ref.read_bytes())==REF and dig(prg.read_bytes())==PRG,'ORIGINAL_INPUT_CHANGED')
    receipt={'status':'PASS_VIRTUAL_EXTENSION','scope':x.scope,'physical_sessions':0, 'entry_sha256':dig(Path(__file__).read_bytes()),
             'virtual_results':{str(p.relative_to(out)):dig(p.read_bytes()) for p in actual}}
    (out/'receipt.json').write_text(json.dumps(receipt,sort_keys=True)+'\n')
    print(json.dumps(receipt,ensure_ascii=False))
if __name__=='__main__': main()
