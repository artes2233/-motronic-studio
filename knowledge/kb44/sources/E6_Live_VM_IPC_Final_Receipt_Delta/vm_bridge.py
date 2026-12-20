#!/usr/bin/env python3
"""Separate local stdio host/bridge for a live B25 VM, never external ECU."""
import argparse,hashlib,json,os,select,secrets,subprocess,sys,time
from pathlib import Path
from endpoint import ID, LOGICAL_KEY, MAX_ATTEMPTS, MAX_FRAME, VALUES, decode, encode

PROTO='motronic-e6-live-vm-v2'
MODE='offline_stock_b25_vm'
NS=1_000_000_000
PIN={
 'rom':'57302f5be00760fae50a1a4e033a19ba7206b0709201f44d5e21f086f4536822',
 'mask':'5923ed1baf97bf52dcd9b01f62e9414239412af846ad310ae63c539a473e61b8',
 'events':'e7b7cd20de12e144a822f320a9db16d4a9b8a4fcdd3785991ffb2df4ca9c3c4a',
}
class OutcomeUnknown(RuntimeError):pass

def digest(path): return hashlib.sha256(Path(path).read_bytes()).hexdigest()

def profile(a):
    actual={k:digest(getattr(a,k)) for k in PIN}
    if actual!=PIN:raise ValueError('stock VM input SHA mismatch')
    items=[PROTO,digest(__file__),digest(Path(__file__).with_name('endpoint.py')),digest(a.worker)]
    items+=list(actual.values())
    return hashlib.sha256(' '.join(items).encode('ascii')).hexdigest()

def integer(x,n=0,m=0xffffffff):return type(x) is int and n<=x<=m

class Pipe:
    def __init__(self,cmd):
        self.p=subprocess.Popen(cmd,stdin=subprocess.PIPE,stdout=subprocess.PIPE,bufsize=0)
        os.set_blocking(self.p.stdin.fileno(),False)
        self.rest=b''
    def receive(self,deadline,limit):
        while b'\n' not in self.rest:
            if len(self.rest)>=limit:raise OutcomeUnknown('oversized IPC frame')
            left=(deadline-time.monotonic_ns())/NS
            if left<=0 or not select.select([self.p.stdout],[],[],left)[0]:
                raise OutcomeUnknown('timeout after IPC request')
            b=os.read(self.p.stdout.fileno(),limit-len(self.rest))
            if not b:raise OutcomeUnknown('IPC exited without correlated reply')
            self.rest+=b
        if time.monotonic_ns()>=deadline:raise OutcomeUnknown('timeout after IPC request')
        line,self.rest=self.rest.split(b'\n',1)
        if self.rest:raise OutcomeUnknown('unsolicited IPC bytes')
        if len(line)+1>limit:raise OutcomeUnknown('oversized IPC frame')
        return line+b'\n'
    def send(self,b):
        if not 0<len(b)<=MAX_FRAME:raise ValueError('invalid outgoing IPC frame')
        try:n=os.write(self.p.stdin.fileno(),b)
        except OSError as exc:raise OutcomeUnknown('IPC write uncertain') from exc
        if n!=len(b):raise OutcomeUnknown('partial IPC request')
    def close(self):
        if self.p.poll() is None:
            self.p.terminate()
            try:self.p.wait(timeout=.4)
            except subprocess.TimeoutExpired:self.p.kill();self.p.wait(timeout=.4)
        self.p.stdin.close();self.p.stdout.close()

def unpack(line):
    v=line.decode('ascii').strip().split()
    if not v or any(not x.isascii() or not x.isdecimal() or len(x)>16 for x in v[1:]):
        raise OutcomeUnknown('malformed VM relay reply')
    return v[0],list(map(int,v[1:]))

def prediction(x,slot):
    w=x['before']
    for _ in range(x['repeat']):
        d=(slot<<8)+128-(w>>16)
        if d==0:return (w&0xffff0000)+0x8000
        w=(w+d*x['gain'])&0xffffffff
    return w

NATIVE=('load_cycle','call_cycle','publish_cycle','value','gain','repeat','before','after')
def checked_witness(x,value,after_boundary):
    if type(x) is not dict or set(x)!=set(NATIVE) or not all(integer(y) for y in x.values()):
        raise OutcomeUnknown('malformed native witness')
    if not (after_boundary<x['load_cycle']<x['call_cycle']<x['publish_cycle'] and
            x['value']==value and x['gain']==9 and x['repeat'] in (1,2) and
            x['after']==prediction(x,value)):
        raise OutcomeUnknown('inconsistent native witness')
    return x

def serve(a,h):
    worker=Pipe([a.worker,a.rom,a.mask,a.events])
    epoch=secrets.token_hex(16)
    def emit(x):sys.stdout.buffer.write(encode(x));sys.stdout.buffer.flush()
    try:
        if worker.receive(time.monotonic_ns()+3*NS,128)!=b'READY\n':raise OutcomeUnknown('VM boot rejected')
        emit(dict(status='READY',protocol=PROTO,build_sha256=h,epoch=epoch,key=LOGICAL_KEY,mode=MODE))
        hist={};gen=0;active=50;last_publish=0;commit_cycle=0
        keys={'op','protocol','build_sha256','epoch','key','txid','deadline_ns'}
        while True:
            raw=sys.stdin.buffer.readline(MAX_FRAME+1)
            if not raw:
                # This seal is an optional check, not an auto-revert.
                until=time.monotonic_ns()+NS
                worker.send(f'F {until}\n'.encode('ascii'))
                if worker.receive(until,128)!=f'SEALED_STOCK {gen} cf78\n'.encode('ascii') or active!=50:
                    raise RuntimeError('session ended without stock seal')
                if worker.p.wait(timeout=.4)!=0:raise RuntimeError('VM seal exit')
                return 0
            try:r=decode(raw)
            except (ValueError,UnicodeError,RecursionError):
                emit(dict(status='BAD_FRAME',txid=None,epoch=epoch));return 2
            tx=r.get('txid');op=r.get('op');deadline=r.get('deadline_ns')
            common=set(r)==keys|({'expected_old','new'} if op=='change' else set())
            def reply(status,**data):emit(dict(status=status,epoch=epoch,txid=tx if type(tx) is str and ID.fullmatch(tx) else None,**data))
            if op not in ('observe','change') or not common:reply('BAD_REQUEST');continue
            if type(tx) is not str or not ID.fullmatch(tx):reply('BAD_TXID');continue
            if r['protocol']!=PROTO or r['build_sha256']!=h:reply('PROFILE_MISMATCH');continue
            if r['epoch']!=epoch:reply('EPOCH_MISMATCH');continue
            if r['key']!=LOGICAL_KEY:reply('UNKNOWN_KEY');continue
            if type(deadline) is not int or not 0<deadline-time.monotonic_ns()<=3*NS:
                reply('DEADLINE_REJECTED');continue
            if op=='change':
                old=r['expected_old'];new=r['new']
                if not(integer(old,50,51) and integer(new,50,51) and old!=new):
                    reply('VALUE_REJECTED');continue
            if tx in hist:
                saved,status,at_gen=hist[tx]
                if saved!=r:reply('TXID_CONFLICT')
                else:reply('DUPLICATE_NO_REAPPLY',historical_status=status,historical_generation=at_gen)
                continue
            if len(hist)>=MAX_ATTEMPTS:reply('SESSION_CAP');continue
            cmd=f'O {deadline}\n' if op=='observe' else f'C {deadline} {old} {new}\n'
            # After this send, any missing/invalid reply ends the session;
            # the relay may NOT report that a commit was rolled back.
            worker.send(cmd.encode('ascii'))
            status,v=unpack(worker.receive(deadline,256))
            if status=='OBSERVED' and op=='observe':
                if len(v)!=10 or v[0]!=gen or v[1]!=active:raise OutcomeUnknown('invalid read response')
                native=checked_witness(dict(zip(NATIVE,v[2:])),v[1],max(last_publish,commit_cycle))
                last_publish=native['publish_cycle']
                reply(status,generation=gen,value=v[1],native=native)
            elif status=='COMMITTED_VM' and op=='change':
                if len(v)!=4 or old!=active or v[:3]!=[gen+1,old,new] or v[3]<=max(last_publish,commit_cycle):
                    raise OutcomeUnknown('invalid commit response')
                gen+=1;active=new;commit_cycle=v[3]
                reply(status,generation=gen,old=old,value=new,boundary_cycle=commit_cycle)
            elif status in ('EXPECTED_MISMATCH','STAGE_DEADLINE_ABORTED','DEADLINE_REJECTED'):
                if v!=[gen] or (status!='DEADLINE_REJECTED' and op!='change'):
                    raise OutcomeUnknown('invalid rejection response')
                if status=='EXPECTED_MISMATCH' and old==active:raise OutcomeUnknown('unexpected active slot mismatch')
                reply(status)
            else:raise OutcomeUnknown('unrecognized VM response')
            hist[tx]=(r,status,gen)
    finally:worker.close()

def demo(a,h):
    child=[sys.executable,'-B',str(Path(__file__).resolve()),'serve','--expect-profile',h]
    for k in ('worker','rom','mask','events'):child += ['--'+k,str(Path(getattr(a,k)).resolve())]
    pipe=Pipe(child)
    try:
        hello=decode(pipe.receive(time.monotonic_ns()+3*NS,MAX_FRAME));epoch=hello.get('epoch')
        expected=dict(status='READY',protocol=PROTO,build_sha256=h,epoch=epoch,key=LOGICAL_KEY,mode=MODE)
        if hello!=expected or type(epoch) is not str or not ID.fullmatch(epoch):
            raise OutcomeUnknown('VM profile greeting mismatch')
        records=[];gen=0;last_cycle=0
        for op,old,new in [('observe',None,50),('change',50,51),('observe',None,51),
                           ('change',51,50),('observe',None,50)]:
            until=time.monotonic_ns()+NS;tx=secrets.token_hex(16)
            req=dict(op=op,protocol=PROTO,build_sha256=h,epoch=epoch,key=LOGICAL_KEY,txid=tx,deadline_ns=until)
            if op=='change':req.update(expected_old=old,new=new)
            pipe.send(encode(req))
            v=decode(pipe.receive(until,MAX_FRAME));shared={'status','epoch','txid','value','generation'}
            if v.get('epoch')!=epoch or v.get('txid')!=tx or not integer(v.get('value'),50,51) or v['value']!=new:
                raise OutcomeUnknown('wrong or mismatched receipt')
            if op=='observe':
                if set(v)!=shared|{'native'} or v['status']!='OBSERVED' or not integer(v['generation'],gen,gen):
                    raise OutcomeUnknown('invalid observe receipt')
                witness=checked_witness(v['native'],new,last_cycle)
                last_cycle=witness['publish_cycle']
            else:
                if set(v)!=shared|{'old','boundary_cycle'} or v['status']!='COMMITTED_VM' or not (
                   integer(v['generation'],gen+1,gen+1) and integer(v['old'],old,old) and
                   integer(v['boundary_cycle'],last_cycle+1)):
                    raise OutcomeUnknown('invalid commit receipt')
                gen+=1;last_cycle=v['boundary_cycle']
            records.append(v)
        pipe.p.stdin.close()
        if pipe.p.wait(timeout=2)!=0:raise OutcomeUnknown('not sealed as original stock')
        print(json.dumps(dict(mode=MODE,build_sha256=h,sealed_stock='cf78',records=records),indent=2))
        return 0
    finally:pipe.close()

def main():
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument('command',choices=('profile','serve','demo'))
    for k in ('worker','rom','mask','events'):ap.add_argument('--'+k,required=True)
    ap.add_argument('--expect-profile')
    a=ap.parse_args()
    try:
        h=profile(a)
        if a.command=='profile':print(h);return 0
        if a.expect_profile!=h:raise ValueError('VM relay profile mismatch')
        return (serve if a.command=='serve' else demo)(a,h)
    except (OutcomeUnknown,ValueError,RuntimeError,OSError,subprocess.TimeoutExpired,RecursionError) as e:
        print(str(e)+'; no automatic retry',file=sys.stderr);return 1
if __name__=='__main__':raise SystemExit(main())

