#!/usr/bin/env python3
"""Reproduce the verified DME31 virtual-only suite from the exact Main VM30 ZIP."""
from pathlib import Path
from tempfile import TemporaryDirectory
import argparse,hashlib,json,os,subprocess,sys,zipfile
R=Path(__file__).resolve().parent
REF='4f326ef067274db1a555c48f25909b91d5094bf04fda5893125308eda9ae9399'
PRG='e92eeb2b994374e2b6621f5ae73211724488f38ccac21206eea9a2353e5ee47b'
RUNNER='ebbe117a404058a2e5a7e94ce01eac20ddc82e1778d84e7dce10bd467065b9d5'
HELPER='91c7767beecec9a7750dd515b748284c5f8c2790c4c2d6ebabb63a3bd33f13e5'
def sha(b):return hashlib.sha256(b).hexdigest()
def need(b,m):
    if not b:raise ValueError(m)
def pin(p,h,maxbytes):
    need(p.is_file() and 0<p.stat().st_size<=maxbytes,'INPUT_SIZE: '+p.name)
    b=p.read_bytes();need(sha(b)==h,'INPUT_SHA: '+p.name);return b
def main():
    parser=argparse.ArgumentParser(description=__doc__)
    for k in ('reference','prg','out'): parser.add_argument('--'+k,required=True,type=Path)
    parser.add_argument('--quick',action='store_true',help='one development pass only, not full acceptance')
    a=parser.parse_args()
    ref=a.reference.resolve(); prg=a.prg.resolve(); out=a.out.resolve()
    pin(ref,REF,500_000); p=pin(prg,PRG,150_000);need(not out.exists(),'OUTPUT_MUST_BE_NEW')
    runtime=R/'runtime'
    runner=pin(runtime/'run_dme31_vm30_seven.py',RUNNER,60_000)
    helper=pin(runtime/'run_dme31_virtual.py',HELPER,40_000)
    files=('ecu.cpp','core58.inc','board.inc','normal_profile.py','normal_dme31.json','dme31.py','drive.py','7951.bin','mask.bin')
    with TemporaryDirectory(prefix='dme31-stock-offline-suite-') as w, zipfile.ZipFile(ref) as z:
        d=Path(w)
        need(len(z.namelist())==len(set(z.namelist()))==37 and z.testzip() is None,'REFERENCE_ZIP_CRC')
        sums=dict((n.removeprefix('./'),h) for h,n in (l.split(maxsplit=1) for l in z.read('SHA256SUMS').decode().splitlines() if l.strip()))
        for n in files:
            b=z.read(n);need(sha(b)==sums[n],'REFERENCE_MEMBER '+n);(d/n).write_bytes(b)
        (d/'DME31.prg').write_bytes(p)
        (d/'run_dme31_vm30_seven.py').write_bytes(runner)
        (d/'run_dme31_virtual.py').write_bytes(helper)
        child={'PATH':os.getenv('PATH',os.defpath),'LC_ALL':'C'}
        args=[sys.executable,'-B',str(d/'run_dme31_vm30_seven.py'),str(out)]
        if a.quick:args.append('--quick')
        run=subprocess.run(args,timeout=145,cwd=d,env=child,check=True)
        need(sha(ref.read_bytes())==REF and sha(prg.read_bytes())==PRG,'ORIGINAL_INPUTS_CHANGED')
    j=out/'receipt.json'
    need(j.exists(),'CAPTURE_WITHOUT_RECEIPT')
    print('verified receipt SHA-256',sha(j.read_bytes()))
if __name__=='__main__':main()
