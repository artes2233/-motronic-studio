#!/usr/bin/env python3
"""Negative real-VM relay fixtures; separate from the successful demo."""
import dataclasses,json,secrets,subprocess,sys,time
from pathlib import Path
from endpoint import decode,encode,LOGICAL_KEY,MAX_FRAME
from vm_bridge import MODE,NS,PIN,PROTO,Pipe,OutcomeUnknown,profile

@dataclasses.dataclass
class Args:
 worker:str
 rom:str
 mask:str
 events:str

def tamper_after_real_vm_commit(a):
    import tempfile,os
    script = """#!/usr/bin/env python3
import os,subprocess,sys
with subprocess.Popen([os.environ['REAL_E6_WORKER'],*sys.argv[1:]],stdin=subprocess.PIPE,stdout=subprocess.PIPE) as w:
    print(w.stdout.readline().decode('ascii').rstrip(),flush=True)
    for command in sys.stdin.buffer:
        w.stdin.write(command);w.stdin.flush()
        wire=w.stdout.readline()
        if not wire: break
        if wire.startswith(b'COMMITTED_VM '):
            with open(os.environ['TRACE_E6_TAMPER'],'ab') as f:f.write(wire)
            if os.environ['E6_TAMPER_KIND']=='eof':break
            fields=wire.decode('ascii').strip().split()
            fields[1]='777'
            wire=(' '.join(fields)+'\\n').encode('ascii')
        sys.stdout.buffer.write(wire);sys.stdout.buffer.flush()
    w.stdin.close()
"""
    with tempfile.TemporaryDirectory(prefix="e6-fault-test-") as d:
        script_path=Path(d)/'worker'
        log=Path(d)/'worker_ack.txt'
        script_path.write_text(script);script_path.chmod(0o700)
        fake=dataclasses.replace(a,worker=str(script_path))
        h=profile(fake)
        cmd=[sys.executable,'-B',str(Path(__file__).with_name('vm_bridge.py')),'serve','--expect-profile',h]
        for k in PIN.keys()|{'worker'}:cmd += ['--'+k,str(Path(getattr(fake,k)).resolve())]
        env_update={'REAL_E6_WORKER':str(Path(a.worker).resolve()),'TRACE_E6_TAMPER':str(log)}
        for fault in ('malformed_generation','eof'):
            env_update['E6_TAMPER_KIND']=fault
            old={k:os.environ.get(k) for k in env_update};os.environ.update(env_update)
            log.unlink(missing_ok=True)
            try:p=Pipe(cmd)
            finally:
                for k,v in old.items():
                    if v is None:os.environ.pop(k,None)
                    else:os.environ[k]=v
            try:
                e=decode(p.receive(time.monotonic_ns()+3*NS,MAX_FRAME))['epoch']
                p.send(encode(dict(op='change',protocol=PROTO,build_sha256=h,epoch=e,key=LOGICAL_KEY,
                                    txid=secrets.token_hex(16),deadline_ns=time.monotonic_ns()+NS,expected_old=50,new=51)))
                try:p.receive(time.monotonic_ns()+NS,MAX_FRAME)
                except OutcomeUnknown:pass
                else:raise AssertionError('relay gave a definitive receipt after losing trustworthy acknowledgement')
                assert p.p.wait(timeout=2)!=0
                ack=log.read_text().splitlines()
                assert len(ack)==1 and ack[0].split()[:4]==['COMMITTED_VM','1','50','51'],ack
                print(f'{fault}: real VM commit logged once; no definitive outward receipt')
            finally:p.close()

def main():
    a=Args(*sys.argv[1:])
    h=profile(a)
    cmd=[sys.executable,'-B',str(Path(__file__).with_name('vm_bridge.py')),'serve','--expect-profile',h]
    for k in PIN.keys()|{'worker'}:cmd += ['--'+k,str(Path(getattr(a,k)).resolve())]
    p=Pipe(cmd)
    try:
        e=decode(p.receive(time.monotonic_ns()+3*NS,MAX_FRAME))['epoch']
        def invoke(op=None,raw=None,**extra):
            r=dict(op=op,protocol=PROTO,build_sha256=h,epoch=e,key=LOGICAL_KEY,txid=secrets.token_hex(16),deadline_ns=time.monotonic_ns()+NS)
            r.update(extra)
            p.send(raw or encode(r))
            m=decode(p.receive(time.monotonic_ns()+NS,MAX_FRAME))
            assert m['epoch']==e
            if raw is None:assert m.get('txid')==r['txid']
            return r,m
        assert invoke('observe')[1]['value']==50
        for delta,expected in [
           (dict(key='not_voluntary'),'UNKNOWN_KEY'),(dict(epoch='0'*32),'EPOCH_MISMATCH'),
           (dict(build_sha256='0'*64),'PROFILE_MISMATCH'),(dict(address=0xEBE4),'BAD_REQUEST'),
           (dict(deadline_ns=time.monotonic_ns()-1),'DEADLINE_REJECTED'),
           (dict(expected_old=True),'VALUE_REJECTED'),
           (dict(expected_old=51,new=50),'EXPECTED_MISMATCH')]:
                fields=dict(expected_old=50,new=51);fields.update(delta)
                _,m=invoke('change',**fields);assert m['status']==expected
        _,m=invoke('observe');assert (m['value'],m['generation'])==(50,0)
        r,m=invoke('change',expected_old=50,new=51);assert m['status']=='COMMITTED_VM' and m['generation']==1
        p.send(encode(r));dup=decode(p.receive(time.monotonic_ns()+NS,MAX_FRAME))
        assert dup['status']=='DUPLICATE_NO_REAPPLY' and dup['historical_generation']==1 and 'value' not in dup
        p.send(encode(dict(r,expected_old=51,new=50)));conflict=decode(p.receive(time.monotonic_ns()+NS,MAX_FRAME))
        assert conflict['status']=='TXID_CONFLICT'
        _,m=invoke('observe');assert (m['value'],m['generation'])==(51,1) and m['native']['value']==51
        assert invoke('change',expected_old=51,new=50)[1]['generation']==2
        _,m=invoke('observe');assert (m['value'],m['generation'])==(50,2) and m['native']['value']==50
        p.p.stdin.close();assert p.p.wait(timeout=2)==0
    finally:p.close()
    # Distinct live worker: malformed incoming NDJSON fences rather than re-syncing.
    p=Pipe(cmd)
    try:
        decode(p.receive(time.monotonic_ns()+3*NS,MAX_FRAME))
        p.send(b'{"op":"observe","op":"change"}\n')
        assert decode(p.receive(time.monotonic_ns()+NS,MAX_FRAME))['status']=='BAD_FRAME'
        assert p.p.wait(timeout=2)==2
    finally:p.close()
    # Commit then close without inverse: do not misreport a completed stock seal.
    p=Pipe(cmd)
    try:
        e=decode(p.receive(time.monotonic_ns()+3*NS,MAX_FRAME))['epoch']
        p.send(encode(dict(op='change',protocol=PROTO,build_sha256=h,epoch=e,key=LOGICAL_KEY,
                            txid=secrets.token_hex(16),deadline_ns=time.monotonic_ns()+NS,expected_old=50,new=51)))
        assert decode(p.receive(time.monotonic_ns()+NS,MAX_FRAME))['status']=='COMMITTED_VM'
        p.p.stdin.close();assert p.p.wait(timeout=2)!=0
    finally:p.close()
    tamper_after_real_vm_commit(a)
    print('live stock VM negative IPC policy, no-replay, malformed fence, verified stock inverse and commit-without-inverse exit PASS')
if __name__=='__main__':main()

