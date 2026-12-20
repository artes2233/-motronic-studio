#!/usr/bin/env python3
"""Run an offline logger over captured Motronic VM traffic. No serial mode."""
import argparse,csv,io,json,os,shutil,sys,tempfile
from pathlib import Path
from ads_link import Event,IdleWitness,P15_L
from fake_base import Fake
from ownership import Mode,LinkSense
from integrated_1554 import Normal1554Link,Normal1554Switch
from status_1554 import STATUS_QUERIES
from read_only_logger import Logger
from capture_integrity import verified_capture

class ReplayInterlock:
    """Local-only relay model, not hardware high-Z or peer confirmation."""
    def __init__(self):
        self.owner=False;self.high=True;self.peer_clear=True
    def sense(self):return LinkSense(self.high,True,self.peer_clear)
    def claim_internal(self):
        if self.owner or not self.high or not self.peer_clear:return False
        self.owner=True;self.peer_clear=False;return True
    def release_internal(self):
        self.owner=False;return self.high
    def expose_external_factory(self):return False
    def withdraw_external_factory(self):return True

class ReplayBackend(Fake):
    def __init__(self, relay):
        super().__init__();self.relay=relay
    def wake(self,*args):
        require(self.relay.owner,'wake without model lease')
        self.relay.high=False
        return super().wake(*args)
    def enqueue(self,*args):
        require(self.relay.owner,'TX without model lease')
        return super().enqueue(*args)
    def release(self,g):
        super().release(g)
        self.relay.high=True

CAP=127
def rows(files,name):
    f=io.StringIO(files[name+'.csv'].decode('utf-8'),newline='')
    return list(csv.DictReader(f,delimiter=';'))
def hx(s):return int(s,16)
def require(condition,msg):
    if not condition:raise ValueError(msg)
def key_for(r):
    a,cmd=hx(r['address']),hx(r['command'])
    if (a,cmd)==(0,8):return 'hlm_adc0'
    if (a,cmd)==(0xcd,1) and hx(r['parameter'])==6:return 'rpm_load_group'
    for key,q in STATUS_QUERIES.items():
        if (a,cmd)==(q.addr,q.command):return key
    raise ValueError('capture query is not in logger allowlist')

def replay(path,sink,*,capture_sha256=None):
    provenance,files=verified_capture(path,capture_sha256)
    native=rows(files,'lifecycle');wire=rows(files,'wire');samples=rows(files,'snapshot_read');cl=rows(files,'client')
    require(all(r['wire_result']=='OK' and r['decoded']==r['sent'] for r in wire),'wire error')
    relay=ReplayInterlock();board=ReplayBackend(relay)
    link=Normal1554Link(board,source_profile='DIOLUM_DME31_NORMAL',wake_route=P15_L,
          known_rates=(10000,),ticks_per_second=3200000,witness_ttl=3000,first_timeout=500000,
          inter_timeout=210000,sync_timeout=20000,ack_delay=3200,key_ack_delay=3200,block_gap=80000)
    switch=Normal1554Switch(link,relay)
    log=Logger(lambda r:sink(dict(r,**provenance)),clock_label='archive_vm_tick')
    def event(row,kind='byte',value=None):
        board.t=int(row['sample_stop'])
        switch.ingest(Event(link.generation,board.t,kind,int(row['decoded']) if value is None else value))
    wakes=[int(r['cycle']) for r in native if r['event']=='native_wake']
    require(len(wakes)==2,'expected exactly two separately captured epochs')
    caps=[];i=j=0
    for epoch in (1,2):
        begin=wire[j];start=int(begin['start']);bit=int(begin['bit'])
        require(j==0 or start>board.t,'nonmonotonic wake')
        require(start>=wakes[epoch-1] and int(begin['decoded'])==0x55,'no matching native wake/synchronization')
        board.t=start-2
        # Models only: archive wake accepted by stock VM; not a live inference of idle.
        lease=switch.acquire(Mode.ONLINE_READ_ONLY,IdleWitness(board.t,'manual-operator',True))
        log.start(switch,lease,wakes[epoch-1])
        event(begin,'sync55',tuple(start+k*bit for k in range(10)));j+=1
        for r in wire[j:j+16]:event(r)
        j+=16
        require(link.core.state=='READY' and link.core.epoch==epoch,'invalid identity/epoch')
        n=0
        while i<len(samples) and int(samples[i]['epoch'])==epoch:
            require(n<CAP,'archive crossed session read cap without reconnect')
            r=samples[i];key=key_for(r);q=link.core.queries[key];p=bytes(map(hx,r['data_hex'].split()))
            require(len(p)==q.size,'capture payload length')
            board.t=link.not_before
            require(switch.ask(lease,board.t,key),'request rejected')
            request=link.core.request
            require(request[1]+1==hx(r['seq']) and q.reply==hx(r['reply']),'capture sequence/type mismatch')
            for row in wire[j:j+len(request)+q.size+3]:event(row)
            j+=len(request)+q.size+3
            require(link.state=='LINK' and link.core.state=='READY','capture frame rejected')
            logged=log.sample(key,board.t,10_000_000)
            require(logged is not None and logged['payload_hex']==p.hex(),'capture payload mismatch')
            i+=1;n+=1
        caps.append(n)
        if epoch==1:
            require(n==CAP and link.core.seq==256,'missing FE/FF read at cap')
            close=[int(r['cycle']) for r in native if r['event']=='native_closed' and int(r['generation'])==epoch and hx(r['pc'])==0x26b0]
            require(len(close)==1 and wakes[0]<close[0]<wakes[1],'no distinct native peer close')
            board.t=link.not_before
            require(switch.graceful(lease,board.t) and link.core.request==(3,0,6,3),'invalid reserved CMD06')
            for r in wire[j:j+3]:event(r)
            j+=3
            require(link.state=='DRAIN_CLOSE','close did not reach local drain')
            # Captured STOP is a local tester TX-end evidence, distinct from ECU 26B0.
            end=[int(r['cycle']) for k,r in enumerate(cl) if r['event']=='STOP' and
                 cl[k-2]['event']=='TX' and hx(cl[k-2]['data'])==3 and
                 link.tx_earliest<=int(r['cycle'])<close[0]]
            require(len(end)==1,'missing captured local terminator stop')
            board.t=end[0];switch.ingest(Event(link.generation,board.t,'tx_done',link.ticket))
            require(link.state=='FENCED' and board.active is None,'failed release')
            log.end(close[0],'native_peer_close',local_tx_stop_ticks=end[0])
            relay.peer_clear=True # archived close, NOT inferred from local TX completion
        else:
            switch.force_release(lease,'end of capture')
            log.end(board.t,'capture_end_peer_close_unobserved')
    require(i==len(samples) and j==len(wire),'extra or missing exchange/bytes')
    tx=[hx(r['data']) for r in cl if r['event']=='TX']
    require([r[1] for r in board.all]==tx,'tester TX bytes differ from capture')
    return dict(status='PASS',mode='offline_capture',samples=sum(caps),per_epoch=caps,tester_tx_verified=len(tx),
                hardware_tested=False,final_peer_close_observed=False,**provenance)
def main(argv=None):
    cli=argparse.ArgumentParser(description=__doc__)
    cli.add_argument('--capture',type=Path,default=Path(__file__).with_name('captures')/'high')
    cli.add_argument('--output','-o',type=Path,help='save validated JSONL exclusively to a new file')
    cli.add_argument('--capture-sha256',help='trusted external manifest SHA-256; bundled captures are pinned')
    args=cli.parse_args(argv)
    temp=None
    def write_record(out,r):print(json.dumps(r,ensure_ascii=False,separators=(',',':')),file=out)
    try:
        if args.output is None:
            # Do not let a downstream consumer see any records before the
            # final byte-validation succeeds. Larger journals can spill locally.
            with tempfile.SpooledTemporaryFile(max_size=262144,mode='w+',encoding='utf-8') as out:
                summary=replay(args.capture,lambda r:write_record(out,r),capture_sha256=args.capture_sha256)
                out.seek(0)
                shutil.copyfileobj(out,sys.stdout)
        else:
            # Publish only a complete verified capture, never replace a user's file.
            with tempfile.NamedTemporaryFile('w',encoding='utf-8',dir=args.output.parent,delete=False) as out:
                temp=Path(out.name)
                summary=replay(args.capture,lambda r:write_record(out,r),capture_sha256=args.capture_sha256)
            os.link(temp,args.output)
    except (ValueError, IndexError, KeyError, OSError, AssertionError) as exc:
        print(json.dumps(dict(status='FAIL',reason=str(exc),verification_failed=True)),file=sys.stderr)
        return 1
    finally:
        if temp is not None:temp.unlink(missing_ok=True)
    print(json.dumps(summary,separators=(',',':')),file=sys.stderr);return 0
if __name__=='__main__':raise SystemExit(main())
