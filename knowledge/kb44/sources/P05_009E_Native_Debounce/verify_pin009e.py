"""Independent PIN009E verifier. Run from project root with one experiment directory."""
import csv
import hashlib
import json
import pathlib
import re
import sys
from bisect import bisect_right
from collections import Counter
from typing import NamedTuple
from generate_pin009e import PHASES,SCENE_SHA,check,events,scene
D=pathlib.Path(sys.argv[1]);A=D/'native'
check(D/'main.cpp','051b5cf7d5ed7fce5e813878291156d6588cd5cfb976208daf0dd6ed23973285')
base=pathlib.Path('coord51/scenario_final.csv');check(base,SCENE_SHA)
assert events(D/'pin.csv')==scene(base)
def csvrows(p):
    with (A/p).open() as f: return list(csv.DictReader(f,delimiter=';'))
def h(x):return int(x,16)
summary=(A/'summary.txt').read_text()
assert all(re.search(r'(?:^|\s)'+re.escape(q)+r'(?:$|\s)',summary) for q in
           ('status=client_done','ROM_check=PASS','software_resets=0','wd=0','overruns=0','collisions=0','HSI_lost=0'))
class Obs(NamedTuple):
    t:int
    pc:int
    r1c:int
    r20:int
    old2:int
    old1:int
    old009e:int
    mask:int
    next1c:int
    next20:int
    next2:int
    next1:int
    next009e:int
P=[];R=[];S=[]
for l in (D/'native.log').read_text().splitlines():
    a=l.split(',')
    if a[0] not in ('PIN_PROOF','STATUS_PROOF','TRANSITION'):continue
    tag,t,*v=a;t=int(t);v=list(map(h,v))
    if tag=='PIN_PROOF':P.append(Obs(t,*v))
    elif tag=='STATUS_PROOF':S.append((t,v[0],v[4],v[5],v[6]))
    else:R.append((t,*v))
bb={}
for r in csvrows('bus.csv'):
    if r['rw']=='R' and r['pc_hex'] in ('bff5','bffa'):
        t=int(r['cycles']);pc=h(r['pc_hex']);addr=h(r['address_hex']);b=h(r['byte_hex'])
        assert addr==(0x6040 if pc==0xbff5 else 0x6041)
        bb[t,pc]=b
phase_starts=[0]+[x[0] for x in PHASES];pin_values=[0]+[x[3] for x in PHASES]
expected_stable=[0xf8,0x38,0x78,0x38,0xf8]
def phase(t):return bisect_right(phase_starts,t)-1
def actual_bus(t,pc):
    m=[bb[i,pc] for i in range(t,t+65) if (i,pc) in bb]
    assert len(m)==1,(t,hex(pc),m)
    return m[0]
groups=[];g=[]
for o in P:
    if o.pc==0xbff5:
        if g:groups.append(g)
        g=[o]
    elif g:g.append(o)
if g:groups.append(g)
rows=[];count=Counter()
for g in groups:
    a=g[0]
    if a.t<5_000_000 or not any(o.pc==0xc05c for o in g): continue
    assert [o.pc for o in g] in [[0xbff5,0xbffa,0xbfff,0xc025,0xc05c],
                               [0xbff5,0xbffa,0xbfff,0xc025,0xc044,0xc05c]],g
    _,b,x,de= g[:4];store=g[-1];ph=phase(a.t)
    v0=actual_bus(a.t,a.pc);v1=actual_bus(b.t,b.pc)
    assert a.next20&255==v0 and b.next20>>8==v1 and v0==pin_values[ph] and v1==0,(a,v0,b,v1)
    assert x.r20==v0|(v1<<8) and x.mask==0x00b8 and x.next20==x.r20^x.mask,(x,v0,v1)
    changed=(x.old2^x.old1)|(x.old1^x.next20)
    decoded=((x.next20&~changed)|(de.old009e&changed))&0xffff
    assert de.r1c==decoded and de.old2==x.old1 and de.old1==x.next20,(x,de,decoded)
    expect_force=bool(decoded&0x80) and not bool(decoded&0x40)
    assert len(g)==5+int(expect_force),(g,decoded)
    expected=decoded
    if expect_force:
        force=g[-2];expected|=0x40
        assert force.r1c==decoded and force.next1c==expected,force
    assert store.r1c==store.next009e==expected,(store,expected)
    if a.t>=phase_starts[ph]+500_000:
        assert expected==expected_stable[ph],(ph,g,expected)
        count[ph]+=1
    rows.append({'cycle':store.t,'phase':ph,'input':v0,'masked':x.next20,'value':expected,'force40':expect_force})
assert set(count)==set(range(5)) and min(count.values())>=4
for k in range(1,5):
    wri=next(o for o in rows if o['phase']==k and o['value']!=expected_stable[k-1])
    assert wri['value']==expected_stable[k] and wri['cycle']-phase_starts[k]<500_000
dynamic=[(a[0],a[1],a[8],a[9]) for a in R if a[0]>5_000_000 and a[8]!=a[9]]
assert [p for _,p,_,_ in dynamic]==[0xc05c]*4
assert [(a,b) for _,_,a,b in dynamic]==[(0xf8,0x38),(0x38,0x78),(0x78,0x38),(0x38,0xf8)]
assert [t for t,_,_,_ in dynamic]==[next(o['cycle'] for o in rows if o['phase']==k and o['value']==expected_stable[k]) for k in range(1,5)]
wire=csvrows('wire.csv');W=[]
for r in wire:
    t,bit,cut,b,idle=(int(r[k]) for k in ('start','bit','cut','sent','idle_after_cut'))
    def level(k):
        if cut and t+k*bit+bit//2>=cut:return idle
        return int(k!=0) if k in (0,9) else (b>>(k-1))&1
    raw=sum(level(k)<<(k-1) for k in range(1,9))
    assert (level(0),level(9),raw,bit,r['wire_result'])==(0,1,int(r['decoded']),320,'OK')
    W.append(raw)
client=csvrows('client.csv')
T=[h(r['data']) for r in client if r['event']=='TX']
assert T==[h(r['data']) for r in client if r['event']=='RX']
assert len(T)==511 and len(W)==514
def inv(q):return [x^255 for x in q]
i=3; j=W[i]+1; ID=W[i:i+j]; i+=j
assert W[:3]==[0x55,0,0x81] and ID[1:3]==[1,0xf6] and ID[-1]==3
assert T[:j]==[0x7e]+inv(ID[:-1])
snap=csvrows('snapshot_read.csv')
plan=[(1,6,0xfe,0xcd,0x2c5a,0xcd),(8,2,0xfb,0,None,None),(1,2,0xfe,0x842,0x2cb4,0x4642),(1,1,0xfe,0x8cf,0x2cb4,0x46cf),(1,1,0xfe,0xb6,0x2c5a,0xb6),(1,1,0xfe,0x9e,0x2c5a,0x9e)]*7
assert len(snap)==len(plan)==42
prior=0;values=[];tr=0;adc=0
adcs=[(int(r['cycle']),int(r['raw10'])) for r in csvrows('adc_conversions.csv') if r['pc']=='2b83' and r['command']=='8']
cs=[r['cycle'] for r in rows]
for k,(s,(cmd,n,typ,arg,pc,mem)) in enumerate(zip(snap,plan)):
    seq=3+2*k; p=[h(a) for a in s['data_hex'].split()];t=int(s['response_cycle'])
    assert [h(s[f]) for f in ('seq','command','reply','address','parameter','epoch')]==[seq,cmd,typ,arg,n if cmd==1 else 0,1]
    assert len(p)==n
    req=[6,seq-1,1,n,arg>>8,arg&255,3] if cmd==1 else [4,seq-1,8,0,3]
    ack=inv(req[:-1]); rep=[n+3,seq,typ,*p,3]
    assert W[i:i+len(ack)]==ack;i+=len(ack)
    start=int(wire[i]['start']);end=int(wire[i+len(rep)-1]['start'])+3200
    assert W[i:i+len(rep)]==rep and 0<=t-end<=240;i+=len(rep)
    tx=req+inv(rep[:-1]);assert T[j:j+len(tx)]==tx;j+=len(tx)
    w=[a for a in S if prior<a[0]<start]
    if pc is not None:
        assert [a[1:] for a in w]==[(pc,cmd,mem+k,b) for k,b in enumerate(p)];tr+=len(w)
        if arg==0x9e:
            q=bisect_right(cs,w[0][0])-1;assert q>=0 and rows[q]['value']&255==p[0]
            values.append([w[0][0],phase(w[0][0]),p[0]])
    else:
        assert not w and {v for c,v in adcs if prior<c<start}=={256*p[0]+p[1]};adc+=1
    prior=t
assert i==len(W) and j==len(T) and tr==77 and adc==7
assert set(ph for _,ph,_ in values)==set(range(5))
assert [v for _,_,v in values]==[0xf8,0x38,0x38,0x78,0x38,0xf8,0xf8]
print(json.dumps({'status':'PASS','native_replies':42,'mem_witness':tr,'adc_fb':adc,'ecu_tx':len(W),'tester_tx':len(T),
 'valid_debounce_groups':len(rows),'stable_debounce_groups_by_phase':dict(sorted(count.items())),
 '009e_raw':values,'C05C_writes_t_pc_before_after':dynamic,
 'claim_limit':'stock B25 modeled board input and native diagnostic transport; no instrument/physical-input or bit label validated'},indent=2))
