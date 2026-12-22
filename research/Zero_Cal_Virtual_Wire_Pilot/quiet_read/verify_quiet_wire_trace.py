"""Offline verification of the single authorized F20A read. Opens no serial port."""
import json
from hashlib import sha256
from pathlib import Path
import sys

def need(condition, message):
    if not condition:
        raise ValueError(message)

def verify(path):
    exact=path.read_bytes()
    rows=[x.split() for x in exact.decode('ascii').splitlines() if x]
    def values(name):
        return [tuple(map(int,x[1:])) for x in rows if x[0]==name]
    need(not any(x[0]=='VM_FAULT' for x in rows),'faulted session')
    end=values('WIRE_END')
    need(len(end)==1 and rows[-1][0]=='WIRE_END' and end[0][1]==6 and end[0][3]==0
         and end[0][5:]==(0,0),'unclean virtual line')
    host=values('HOST_TX_DONE')
    boot=host[0]
    request=host[1:]
    need(boot[2]==165 and [x[2] for x in request]==[82,44,88,1,39],'not the fixed read-only command')
    received=[x for x in values('GUEST_RX') if x[0]>=request[0][0]]
    need(len(received)==len(request),'guest receive count')
    reads=values('GUEST_SBUF_READ')
    for i,((start,done,byte), rx) in enumerate(zip(request,received)):
        n=request[i+1][0] if i+1<len(request) else end[0][0]
        need(rx[0]==start and start<rx[1]<=done and rx[2]==byte and rx[-1]==0
             and any(rx[1]<=q[0]<n and q[2]==byte for q in reads),'host/RX/SBUF chain')
    first_after=request[-1][1]
    tx=[x for x in values('GUEST_TX_START') if x[0]>first_after]
    peer=[x for x in values('PEER_RX') if x[0]>first_after]
    need(len(tx)==len(peer)==7,'reply length')
    for t,p in zip(tx,peer):
        need(p[0]-t[0]==2 and p[1]-p[0]==168 and p[2]==t[2] and p[3]==1
             and any(p[1]<=done[0]<=p[1]+16 and done[2]==p[2] for done in values('GUEST_TX_DONE')),
             'reply not joined across the line')
    f=[p[2] for p in peer]
    need(f[:5]==[170,91,44,88,1] and f[-1]==sum(f[2:-1])%256,'bad response envelope or SUM8')
    mem=[x for x in values('WIRE_WATCHED_RAM') if x[4]==0]
    need(len(mem)==1 and mem[0][1:]==(65360,22572,f[5],0) and
         peer[4][1]<mem[0][0]<tx[5][0],'actual protocol load must precede the transmitted payload')
    need(end[0][0]>peer[-1][1],'premature OFF')
    return dict(result='ONE_BYTE_VIRTUAL_READ',address='582C',value=f'{f[5]:02X}',reply_hex=bytes(f).hex(),
                trace_sha256=sha256(exact).hexdigest(),protocol_load_tick=mem[0][0],
                request_completed_tick=first_after,reply_completed_tick=peer[-1][1],off_tick=end[0][0])

if __name__=='__main__':
    for name in sys.argv[1:]:
        print(json.dumps(verify(Path(name)),sort_keys=True))
