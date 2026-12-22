"""Read-only verifier for Studio 1.3.6 map evidence. No device, process or network I/O."""
import argparse, hashlib, json, re, sys
from collections import deque
from pathlib import Path
HERE=Path(__file__).resolve().parent
B25='57302f5be00760fae50a1a4e033a19ba7206b0709201f44d5e21f086f4536822'
SPAN=320000
LIMIT=480000000
class Bad(ValueError): pass
def req(x,msg):
    if not x: raise Bad(msg)
def number(s):
    req(bool(re.fullmatch(r'[0-9]+',s)),'malformed number')
    return int(s)
def frame(s,n,op):
    a=s.split(' '); req(len(a)==n and (op is None or a[0]==op),'invalid frame '+str(op))
    return list(map(number,a[1:] if op is not None else a))
def digest(p):
    return hashlib.sha256(Path(p).read_bytes()).hexdigest()
def verify(path,rom=None,studio=None,worker=None,fixture=False):
    raw=Path(rom).read_bytes() if rom else b''
    ranges=[(int(a,16),int(b,16),c) for a,b,c in re.findall(r'\{0x([0-9A-F]+),0x([0-9A-F]+)\}, // ([0-9A-F]+)',(HERE/'ranges.inc').read_text())]
    req(len(ranges)==99,'map index missing')
    seq=0; last_ms=-1; run=None; started=False; off=False; clear=False
    rev=0; desired=0; seen_rev=0; actions={}; observations={}
    wait_hit={}; prior=0; slot=0; steps=0; history=deque(maxlen=200)
    first_ms=0; off_ms=0
    with Path(path).open(encoding='utf-8-sig') as f:
        for line in f:
            a=line.rstrip('\r\n').split('\t'); req(len(a)>=6,'short record')
            ser,rid,pid,ms,op,*x=a
            req(number(ser)==seq and bool(re.fullmatch(r'[a-f0-9]{32}',rid)) and number(pid)>0,'sequence/identity')
            key=(rid,pid); now=number(ms); req(now>=last_ms,'clock backwards')
            if run is None: run=key
            req(run==key,'foreign run/process'); last_ms=now; seq+=1
            if op=='OPEN':
                req(not started and seq==1 and len(x)==6,'duplicate or invalid OPEN')
                mode,os,iso,rs,ss,ws=x
                req(os=='Win32NT' and iso=='isolated' and all(re.fullmatch('[0-9a-f]{64}',t) for t in (rs,ss,ws)),'invalid receipt')
                req(len(raw)==32768 and hashlib.sha256(raw).hexdigest()==rs,'ROM mismatch')
                if fixture: req(mode=='SYNTHETIC','not a fixture')
                else:
                    req(mode=='VM' and rs==B25 and studio and worker,'native identity files required')
                    req(digest(studio)==ss and digest(worker)==ws,'independent build IDs mismatch')
                started=True; first_ms=now; continue
            req(started,'missing OPEN')
            if op=='INPUT':
                req(not off and len(x)==3,'input after OFF or malformed')
                ver,pct,at=map(number,x)
                req(ver==rev+1 and pct<=100 and pct!=desired and at==prior,'input lineage')
                rev=ver; desired=pct; actions[rev]=(pct,at)
            elif op=='SLOT':
                req(not off and len(x)>=5,'slot after OFF or malformed')
                ver,pct=map(number,x[:2]); inp=frame(x[2],8,None); s=frame(x[3],15,'S')
                i,start,end,newsteps,rpm,count,*ram=s
                req(i==slot and start==prior and (i+1)*SPAN<=end<(i+1)*SPAN+200 and newsteps>steps,'discontinuous slot')
                req(seen_rev<=ver<=rev and pct==(actions[ver][0] if ver else 0),'unapplied/foreign input')
                req(inp[0]==1 and inp[1]==rpm and rpm<=6800000 and all(n<=1023 for n in inp[2:]) and all(n<=255 for n in ram),'worker frame mismatch')
                req(len(x)==5+count and count<=99 and x[4]=='HITS','count mismatch')
                ids=set(); hs=[]
                for line in x[5:]:
                    k,n,t,pc,addr,v=frame(line,7,'H')
                    req(1<=k<=99 and k not in ids and 1<=n<=360000 and start<=t<end and pc<65536 and i>=25 and rpm>=40000,'stale/invalid native hit')
                    lo,hi,name=ranges[k-1];req(lo<=addr<hi and raw[addr-32768]==v,'wrong map/cell/value')
                    ids.add(k); hs.append((t,k,addr,v,pc,n))
                for h in sorted(hs): history.append(h)
                # A previous frame in the rolling UI/historical cache cannot satisfy this pair.
                wait_hit=(ver,end,{(h[0],h[1],h[2],h[3]) for h in hs},now,inp[3]) if ver and actions[ver][1]>LIMIT and hs else None
                seen_rev=ver; prior=end; steps=newsteps; slot+=1
            elif op=='VIEW':
                req(len(x)==10,'invalid UI fields')
                ss,t,k,addr,v,nh,live_ram,live_rows,done,history_tag=x
                req(number(nh)<=200 and live_ram in ('0','1') and live_rows in ('0','1') and done in ('0','1') and history_tag in ('0','1'),'invalid UI status')
                if off:
                    req((ss,t,k,addr,v)==('-','-','-','-','-') and live_ram=='0' and live_rows=='0' and number(nh)==len(history)>0 and history_tag=='1','stale UI, missing history or bad label')
                    clear=clear or done=='1'
                elif ss!='-' and t!='-' and wait_hit:
                    ver,ended,hits,received,tps=wait_hit
                    if number(ss)==slot-1 and now-received<850 and (number(t),number(k),number(addr),number(v)) in hits and live_ram=='1' and live_rows=='1':
                        pct,at=actions[ver]
                        if ver not in observations:
                            observations[ver]={'rev':ver,'pedal_pct':pct,'slot':number(ss),'tick':number(t),'map':ranges[number(k)-1][2],'cell_cpu_hex':hex(number(addr)),'raw':number(v),'worker_input_adc2':tps}
            elif op=='OFF':
                req(not off and len(x)==1 and frame(x[0],3,'OFF')==[slot,prior],'invalid OFF acknowledgement')
                off=True;off_ms=now
            else: raise Bad('unknown record '+op)
    req(off and clear and prior>LIMIT and off_ms>first_ms,'missing end/clear/time')
    pair=next(((a,b) for a in sorted(observations) for b in [a+1] if b in observations and actions[a][0]>0 and actions[b][0]==0 and observations[a]['worker_input_adc2']!=observations[b]['worker_input_adc2'] and (a==1 or actions[a-1][0]==0)),None)
    req(pair,'missing displayed fresh hit for completed press and release after 60s')
    return dict(status='FIXTURE_ONLY' if fixture else 'CAPTURE_CONSISTENT',run=run[0],ui_pid=int(run[1]),slots=slot,model_seconds=prior/8e6,elapsed_ms=off_ms-first_ms,transitions=[observations[v] for v in pair],physical_test=False)
def main():
    p=argparse.ArgumentParser();p.add_argument('journal');p.add_argument('--rom',required=True);p.add_argument('--studio');p.add_argument('--worker');p.add_argument('--fixture',action='store_true');a=p.parse_args()
    try: result=verify(a.journal,a.rom,a.studio,a.worker,a.fixture)
    except (OSError,ValueError,IndexError) as e: print('REJECT: '+str(e),file=sys.stderr);return 2
    print(json.dumps(result,ensure_ascii=False));return 0
if __name__=='__main__': sys.exit(main())
