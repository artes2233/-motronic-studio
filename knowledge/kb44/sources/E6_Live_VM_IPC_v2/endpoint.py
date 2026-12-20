"""Ephemeral local simulator: no serial, bus, device, firmware or stock VM."""
import hashlib
import json
from pathlib import Path
import re
import secrets
import sys
import time

PROTOCOL='motronic-e6-simulator-v1'
LOGICAL_KEY='e6_demo'
BUILD_SHA=hashlib.sha256(Path(__file__).read_bytes()).hexdigest()
MAX_FRAME=1024
MAX_ATTEMPTS=32
MAX_DEADLINE_NS=5_000_000_000
VALUES=(50,51)
ID=re.compile(r'[0-9a-f]{32}\Z')

def _object(pairs):
    out={}
    for k,v in pairs:
        if k in out:raise ValueError('duplicate JSON field')
        out[k]=v
    return out

def decode(line):
    if not line.endswith(b'\n') or len(line)>MAX_FRAME:raise ValueError('invalid frame length')
    value=json.loads(line.decode('ascii'),object_pairs_hook=_object,
                     parse_constant=lambda s: (_ for _ in ()).throw(ValueError('nonfinite JSON')))
    if type(value) is not dict:raise ValueError('expected object')
    return value

def encode(value):
    line=(json.dumps(value,sort_keys=True,separators=(',',':'),allow_nan=False)+'\n').encode('ascii')
    if len(line)>MAX_FRAME:raise ValueError('oversized output frame')
    return line

class Endpoint:
    """Publish candidate only after private readback and deadline validation.

    stage_readback and clock are test-only dependency injection on construction,
    never input fields and never linked to external state.
    """
    def __init__(self,*,clock=time.monotonic_ns,stage_readback=lambda staged: staged):
        self.epoch=secrets.token_hex(16);self.value=50
        self.clock=clock;self.stage_readback=stage_readback
        self.seen={};self.generation=0
    def greeting(self):
        return dict(status='READY',protocol=PROTOCOL,build_sha256=BUILD_SHA,epoch=self.epoch,
                    key=LOGICAL_KEY,mode='ephemeral_simulator')
    def _reply(self,status,txid=None,**extra):
        return dict(status=status,txid=txid,epoch=self.epoch,**extra)
    def handle(self,req):
        if type(req) is not dict:return self._reply('BAD_REQUEST')
        common={'op','protocol','build_sha256','epoch','key','txid','deadline_ns'}
        op=req.get('op')
        if type(op) is not str or op not in ('observe','change'):
            return self._reply('BAD_REQUEST')
        if set(req)!=common|({'expected_old','new'} if op=='change' else set()):
            return self._reply('BAD_REQUEST')
        txid=req['txid']
        if type(txid) is not str or not ID.fullmatch(txid):return self._reply('BAD_TXID')
        if req['protocol']!=PROTOCOL or req['build_sha256']!=BUILD_SHA:
            return self._reply('PROFILE_MISMATCH',txid)
        if req['epoch']!=self.epoch:return self._reply('EPOCH_MISMATCH',txid)
        if req['key']!=LOGICAL_KEY:return self._reply('UNKNOWN_KEY',txid)
        deadline=req['deadline_ns'];now=self.clock()
        if type(deadline) is not int or not 0<deadline-now<=MAX_DEADLINE_NS:
            return self._reply('DEADLINE_REJECTED',txid)
        if op=='change':
            old,new=req['expected_old'],req['new']
            if any(type(v) is not int or v not in VALUES for v in (old,new)) or old==new:
                return self._reply('VALUE_REJECTED',txid)
        previous=self.seen.get(txid)
        if previous is not None:
            if req!=previous[0]:return self._reply('TXID_CONFLICT',txid)
            return self._reply('DUPLICATE_NO_REAPPLY',txid,historical_status=previous[1],
                               historical_generation=previous[2])
        if len(self.seen)>=MAX_ATTEMPTS:return self._reply('SESSION_CAP',txid)
        if op=='observe':
            status='OBSERVED';reply=self._reply(status,txid,value=self.value,generation=self.generation)
        elif self.value!=old:
            status='EXPECTED_MISMATCH';reply=self._reply(status,txid)
        else:
            # Any staged exception/mismatch/timeout leaves public value unchanged.
            try:readback=self.stage_readback(new)
            except Exception:readback=None
            if self.clock()>=deadline:
                status='STAGE_DEADLINE_ABORTED';reply=self._reply(status,txid)
            elif type(readback) is not int or readback!=new:
                status='READBACK_ABORTED';reply=self._reply(status,txid)
            else:
                status='COMMITTED_SIMULATED'
                self.value=readback;self.generation+=1
                reply=self._reply(status,txid,old=old,value=readback,generation=self.generation)
        self.seen[txid]=(dict(req),status,self.generation)
        return reply

def serve(source,sink):
    model=Endpoint()
    def emit(obj):sink.write(encode(obj));sink.flush()
    emit(model.greeting())
    while True:
        line=source.readline(MAX_FRAME+1)
        if not line:return 0
        # Malformed bytes terminate the session rather than scan for a new request.
        try:req=decode(line)
        except (UnicodeError,ValueError,RecursionError):
            emit(model._reply('BAD_FRAME'));return 2
        emit(model.handle(req))

if __name__=='__main__':raise SystemExit(serve(sys.stdin.buffer,sys.stdout.buffer))
