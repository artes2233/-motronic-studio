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
wire_rows=[]
for line in (root/'only_shared.err').read_text().splitlines():
    f=line.split()
    if f[0]=='PEER_RX' and f[4]=='1':
        wire_rows.append((int(f[1]),int(f[2]),int(f[3])))
start=0
while start+26<=len(wire_rows):
    frame=wire_rows[start:start+26]
    data=bytes(x[2] for x in frame)
    if data[:2]==bytes([0xaa,0x55]) and client.sum8(data[2:25])==data[25]:
        if start+26<len(wire_rows):
            # An ordinary receiver can use checked frame boundaries and line idle,
            # never PC, echo flags, RX registers, or internal readiness signals.
            last_stop=frame[-1][1]+8
            next_start=wire_rows[start+26][0]-2
            frames.append((last_stop,next_start))
        start+=26
    else:start+=1
def slots():
    selected=0
    for end,next_start in frames:
        if next_start-end<420:continue
        idle=int(sys.argv[1]) if len(sys.argv)>1 else 96
        t=end+idle
        if t+176<next_start:
            yield t
            selected+=1
            if selected==5:return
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
                w=root/'worker_wire_shared'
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
    print('REQUEST/OUTPUT',*[x for x in hist if x.startswith(('HOST_TX_DONE ','GUEST_RX ','GUEST_RX_BAD','GUEST_RX_ABORT','WIRE_END'))],sep='\n')
    print('PARSER READ',got.hex() if got else None,err)
    (root/f'public_idle_raw_private_{sys.argv[1]}.log').write_text(peer.wire)
    (root/f'public_idle_receipt_{sys.argv[1]}.json').write_text(json.dumps(
        dict(firmware_sha=h((root/'probe-inputs/7951.bin').read_bytes()),
             measurement='actual-config-software-line-not-14400',result=None if got is None else got.hex(),
             error=err,exit=peer.run.returncode,transcript_sha=h(peer.run.stderr),counts=counts),indent=2))
sys.exit(0 if got is not None else 2)
