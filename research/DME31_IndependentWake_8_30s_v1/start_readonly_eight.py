#!/usr/bin/env python3
"""Reproduce one auditable eight-channel stock virtual DME31 suite, no hardware."""
import argparse,hashlib,json,os,pathlib,subprocess,sys,tempfile,zipfile
Path=pathlib.Path;HERE=Path(__file__).resolve().parent
REFERENCE='4f326ef067274db1a555c48f25909b91d5094bf04fda5893125308eda9ae9399'
PRG='e92eeb2b994374e2b6621f5ae73211724488f38ccac21206eea9a2353e5ee47b'
H=lambda b:hashlib.sha256(b).hexdigest()
def want(x,m):
    if not x:raise ValueError(m)
def pin(p,h,lim):
    want(p.is_file() and 0<p.stat().st_size<=lim,'INPUT_FILE '+p.name)
    b=p.read_bytes();want(H(b)==h,'INPUT_SHA '+p.name);return b
def main():
    pa=argparse.ArgumentParser(description=__doc__)
    pa.add_argument('--reference',type=Path,required=True);pa.add_argument('--prg',type=Path,required=True)
    pa.add_argument('--out',type=Path,required=True);pa.add_argument('--quick',action='store_true',help='one live virtual process, not suite acceptance')
    a=pa.parse_args()
    ref=a.reference.resolve(); prg=a.prg.resolve(); out=a.out.resolve()
    p=pin(prg,PRG,150_000);pin(ref,REFERENCE,500_000);want(not out.exists(),'OUTPUT_DIRECTORY_MUST_BE_NEW')
    runtime=HERE/'runtime'
    m=json.loads((runtime/'source_manifest.json').read_bytes())
    safe={'run_dme31_eight_pc_free.py','run_dme31_vm30_seven.py','run_dme31_fixed_wake_idle.py',
          'wake_probe.py','run_dme31_virtual.py','wake_source_pin.json'}
    want(set(m)==safe,'PACKAGED_SOURCE_ALLOWLIST')
    staged=('ecu.cpp','board.inc','core58.inc','dme31.py','normal_profile.py','normal_dme31.json','drive.py','7951.bin','mask.bin')
    with zipfile.ZipFile(ref) as z,tempfile.TemporaryDirectory(prefix='eight-channel-stock-virtual-suite-') as tmp:
        d=Path(tmp);want(z.testzip() is None and len(set(z.namelist()))==len(z.namelist())==37,'REFERENCE_CRC')
        sums=dict((n.removeprefix('./'),h) for h,n in (q.split(maxsplit=1) for q in z.read('SHA256SUMS').decode().splitlines() if q.strip()))
        for n in staged:
            b=z.read(n);want(H(b)==sums[n],'REFERENCE_MEMBER_SHA '+n);(d/n).write_bytes(b)
        (d/'DME31.prg').write_bytes(p)
        for n,h in m.items():(d/n).write_bytes(pin(runtime/n,h,60_000))
        cmd=[sys.executable,'-B',str(d/'run_dme31_eight_pc_free.py'),str(out)]
        if a.quick:cmd.append('--quick')
        cp=subprocess.run(cmd,cwd=d,env={'LC_ALL':'C','PATH':os.getenv('PATH',os.defpath)},timeout=155)
        want(H(ref.read_bytes())==REFERENCE and H(prg.read_bytes())==PRG,'ORIGINAL_INPUTS_CHANGED')
        want(cp.returncode==0,'VIRTUAL_TEST_RETURNED_FIRST_GAP')
    result=json.loads((out/'receipt.json').read_bytes())
    status='PASS_EIGHT_QUICK_NOT_FULL_ACCEPTANCE' if a.quick else 'PASS_EIGHT_JOB_30S_WITH_FIXED_DIGITAL_WAKE'
    want(result['status']==status and result['physical_sessions']==0,'RUNTIME_ACCEPTANCE_SCOPE')
    print(json.dumps({'entry_status':status,'entry_sha256':H(Path(__file__).read_bytes()),'physical_sessions':0,
                      'runtime_receipt_sha256':H((out/'receipt.json').read_bytes()),
                      'normalized_a1_capture':result['runs']['step_A1']['native_capture_sha256']}))
if __name__=='__main__':main()
