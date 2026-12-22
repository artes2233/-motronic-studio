"""Owner-authored read client through software-only virtual UART line."""
from pathlib import Path
from collections import Counter
from hashlib import sha256
from tempfile import TemporaryDirectory
import json
import subprocess,sys
import m31_bootwin_q_client as client
root=Path(__file__).resolve().parent
def h(b): return sha256(b).hexdigest()
assert h((root/'m31_bootwin_q_client.py').read_bytes())=='729af095714e7aee51fe1eac3ac7dd743d744302e7bd73a6050bef91fb7a13e7'
assert h((root/'probe-inputs/7951.bin').read_bytes())=='f0ddb26d396827a4e8e8911abcc824057a2149f74b69284499ce6bb1d63f88fb'
assert h((root/'probe-inputs/mask.bin').read_bytes())=='5923ed1baf97bf52dcd9b01f62e9414239412af846ad310ae63c539a473e61b8'
assert h((root/'probe-inputs/boot.csv').read_bytes())=='416c503e269afee9b76a0995add82b8be6dce378fbaf6ba2fc8c5375ad69eb83'
base=(root/'tape.txt').read_bytes()
assert h(base)=='d12d3c0f477c0fd9a7a987bb5288ba538b4b598e78b8054ace395c8d5ae338a0'
tape=b'\n'.join(base.splitlines()[:75])+b'\n0 0 0 0 0 0 0 0\n'
frames=[]
for line in (root/'matched_divisor_probe.err').read_text().splitlines():
    if line.startswith('GUEST_TX_START '):
        _,t,_,_,con,_,period=line.split()
        if 23800000<=int(t)<25000000:frames.append((int(t),int(t)+11*int(period)))
def slots():
    start=23808000
    for i in range(5):
        while any(start<b+120 and start+176+120>a for a,b in frames):
            start+=32
        yield start
        start+=12000
class Peer:
    def __init__(self):
        self.packets=[]
        self.out=b''
        self.run=None
    def write(self,b):
        self.packets.extend(b);return len(b)
    def flush(self):pass
    def reset_input_buffer(self):self.out=b''
    def read(self,n):
        if self.run is None:
            # Planned ordinary host input only; the guest clocks, registers,
            # queues, and reads are not set by this test.
            assert len(self.packets)==6
            a,*read=self.packets
            ledger='16 1\n'+f'160520 {a} 208 1 10\n'+''.join(f'{t} {v} 16 1 11\n' for t,v in zip(slots(),read))
            self.ledger=ledger
            with TemporaryDirectory(prefix='zero-kline-read-') as d:
                f=Path(d)/'frames.txt';f.write_text(ledger)
                w=root/'worker_wire_read_route'
                self.run=subprocess.run([str(w),'boot.csv',str(f)],cwd=root/'probe-inputs',input=tape,capture_output=True,timeout=45)
            self.wire=self.run.stderr.decode('ascii')
            self.out=bytes(int(a.split()[3]) for a in self.wire.splitlines()
                           if a.startswith('PEER_RX ') and a.split()[4]=='1')
        r=self.out[:n];self.out=self.out[n:]
        if not r:raise TimeoutError('software wire transcript exhausted')
        return r
peer=Peer()
client.enter_mode1(peer)
got=None;err=None
try:
    got=client.read_mem(peer,0x582c,1,timeout=30,inter_byte_delay=0)
except TimeoutError as e:err=str(e)
if peer.run is not None:
    print('INPUT PLAN',peer.ledger.replace('\n','; '))
    print('OUTPUT',peer.run.returncode,peer.run.stdout.splitlines()[-1:])
    hist=peer.wire.splitlines();counts=Counter(x.split()[0] for x in hist)
    print('EVENT COUNTS',dict(counts))
    print('REQUEST/OUTPUT',*[x for x in hist if x.startswith(('HOST_TX_DONE ','GUEST_RX ','GUEST_RX_BAD','GUEST_RX_ABORT','GUEST_SBUF_READ ','WIRE_END'))],sep='\n')
    print('PARSER READ',got.hex() if got else None,err)
    (root/'routed_read_raw_private.log').write_text(peer.wire)
    (root/'routed_read_pilot_receipt.json').write_text(json.dumps(
        dict(firmware_sha=h((root/'probe-inputs/7951.bin').read_bytes()),
             measurement='actual-config-software-line-not-14400',result=None if got is None else got.hex(),
             error=err,exit=peer.run.returncode,transcript_sha=h(peer.run.stderr),counts=counts),indent=2))
sys.exit(0 if got is not None else 2)
