#!/usr/bin/env python3
import bisect,collections,csv,hashlib,pathlib,sys
control,target,rom=map(pathlib.Path,sys.argv[1:])
b=rom.read_bytes()
assert hashlib.sha256(b).hexdigest()=='57302f5be00760fae50a1a4e033a19ba7206b0709201f44d5e21f086f4536822'
assert b[0x78c4:0x78ce].hex()=='c9040505708325253535'
cells=list(b[0x78ca:0x78ce]);offsets=list(b[0x78c6:0x78ca])
base=256-sum(offsets)
xs=[base]
for d in offsets[:-1]: xs.append(xs[-1]+d)
assert xs==[3,8,13,125]
def rows(p):return list(csv.DictReader(p.open(),delimiter=';'))
def numbers(xs,hexes,nonstrings=()):
 for r in xs:
  yield {k:(v if k in nonstrings else int(v,16 if k in hexes else 10)) for k,v in r.items()}
def lerp(x,edit):
    ys=cells[:];ys[2]=edit
    if x<=xs[0]:return ys[0]*256
    for i,xx in enumerate(xs[1:]):
        if x<xx:
            n=256*(x-xs[i])*(ys[i+1]-ys[i]);q=abs(n)//(xx-xs[i])
            return ys[i]*256+(q if n>=0 else -q)
    return ys[-1]*256
def w(r):return (r['r52']<<16)|r['r50']
def out(r):return (r['post4528']<<16)|r['post4526']
def wanted(r,target):
    w0=w(r)
    for i in range(r['repeat']):
        d=target-(w0>>16)
        if d==0:return (w0&0xffff0000)+0x8000
        w0=(w0+d*r['gain'])&0xffffffff
    return w0
def actual(p,treat):
    ms=list(numbers(rows(p/'f8c4_mailbox.csv'),{'next_pc'},{'event'}))
    assert [m['diagnostic_replies'] for m in ms]==[12,12,16,16]
    assert [m['event'] for m in ms]==['host_submit','vm_commit' if treat else 'control_no_mutation']*2
    assert [m['actual'] for m in ms]==([53,55,55,53] if treat else [53]*4)
    for i,(a,v) in enumerate((ms[:2],ms[2:]),1):
        assert a['id']==v['id']==i and a['request_cycle']==a['event_cycle']==v['request_cycle']<v['event_cycle']<v['deadline']
        assert v['next_pc']==0x9382 and v['diagnostic_epoch']==1
    t0,t1=ms[1]['event_cycle'],ms[3]['event_cycle']
    readers=list(numbers(rows(p/'f8c4_reads.csv'),{'pc','address'}))
    reader_clocks=[r['cycle'] for r in readers]
    # Group related native operations explicitly and reject incomplete/unexpected call sequences.
    sample=[]; group=[]
    for r in numbers(rows(p/'f8c4_native.csv'),{'point','next'}):
        if r['point']==0x9357:
            assert not group
        group.append(r)
        if r['point']==0x93d0:
            assert [q['point'] for q in group]==[0x9357,0x935e,0x9375,0x937d,0x93d0],group
            a,m,c,wf,d=group;group=[]
            assert a['descriptor']==0x82ca and a['base']==0xf8ce and c['next']==0xbcf7
            assert a['axis']==m['axis']==c['axis']
            active=treat and t0<a['cycle']<t1
            slot=55 if active else 53
            q=lerp(a['axis'],slot)
            assert m['r48']==m['r54']==c['r54']==q,(a,m,c,slot,q)
            assert out(c)==w(c) and c['gain']==218
            target=(q&0xff00)+128
            assert wf['r54']==target and out(wf)==w(wf)==wanted(c,target),(c,wf,target)
            raw=readers[bisect.bisect_left(reader_clocks,a['cycle']):bisect.bisect_left(reader_clocks,m['cycle'])]
            if active:
                assert a['axis']==25 and q==14026
                assert any(r['address']==0xf8cc and r['byte']==55 for r in raw)
                assert any(r['address']==0xf8cd and r['byte']==53 for r in raw)
            sample.append((a,m,c,wf,d,active))
    assert not group
    assert (p/'memory.bin').read_bytes()[32768:]==b
    return sample,ms
ac,am=actual(control,False);bc,bm=actual(target,True)
print('control/edited completed native maps',len(ac),len(bc),'edited witness count',sum(v[5] for v in bc))
stock={v[0]['cycle']:v for v in ac}
first=next(v for v in bc if v[5]);old=stock[first[0]['cycle']]
assert w(first[2])==w(old[2]) and first[2]['repeat']==old[2]['repeat']
expected=out(first[3])-out(old[3]);assert expected==55808*first[2]['repeat']
print('first actual changed sample',first[2]['cycle'],'C9',first[0]['axis'],'stock/edited Q8',old[1]['r54'],first[1]['r54'],
      'W_in',w(first[2]),'stock/edited W_out',out(old[3]),out(first[3]),'delta',expected)
restored=next(v for v in bc if v[0]['cycle']>bm[-1]['event_cycle'])
assert restored[1]['r54']==13568 and restored[2]['repeat']
still=wanted(restored[2],13952)
assert still!=out(restored[3])
print('first restored sample',restored[2]['cycle'],'W_in',w(restored[2]),'actual stock-restored W_out',out(restored[3]),'same-history if retained 55',still)

def no_time(r, keys):return {k:r[k] for k in r if k not in keys}
sw0,sw1=(bm[i]['event_cycle'] for i in (1,3))
snapA,snapB=(rows(d/'snapshot_read.csv') for d in (control,target))
assert len(snapA)==len(snapB)==133 and snapA[:12]==snapB[:12]
assert all(no_time(x,{'response_cycle'})==no_time(y,{'response_cycle'}) for x,y in zip(snapA,snapB))
inside=[(i,q) for i,q in enumerate(snapB,1) if 3*sw0<int(q['response_cycle'])<3*sw1]
assert [i for i,q in inside]==[13,14,15,16]
print('Active overlay complete factory replies (payloads all identical):')
for i,q in inside:
 print(i,q['seq'],q['address'],q['data_hex'].strip(),snapA[i-1]['response_cycle'],q['response_cycle'])
for f,k,count in [('wire.csv',{'start','cut','sample_stop'},1615),('client.csv',{'cycle'},4830)]:
 a,b=[rows(d/f) for d in (control,target)]
 assert len(a)==len(b)==count
 assert all(no_time(x,k)==no_time(y,k) for x,y in zip(a,b))
 print(f,'time differences',sum(x!=y for x,y in zip(a,b)), 'of',count)
assert sum(a['response_cycle']!=b['response_cycle'] for a,b in zip(snapA,snapB))==41
fa,fb=(rows(d/'exchange.csv') for d in (control,target))
raw=[(i,a,b) for i,(a,b) in enumerate(zip(fa,fb),1) if no_time(a,{'ack_cycle'})!=no_time(b,{'ack_cycle'})]
assert len(fa)==len(fb)==1799 and len(raw)==1
i,a,b=raw[0]
assert i==353 and a['data_hex']=='17ff14ca45' and b['data_hex']=='17ff14e645'
assert (a['word_le_raw'],b['word_le_raw'])==('17866','17894')
print('Different internal board frame (not K-line; digital observation, not causal proof of injector behavior):',i,a['data_hex'],b['data_hex'])

passive_outputs=['wire.csv','client.csv','snapshot_read.csv','lifecycle.csv','lattice.csv','uart.bin','serial.csv']
for f in passive_outputs:
    x,y=(p.joinpath(f).read_bytes() for p in [control,target])
    print(f,'identical' if x==y else 'DIFF',hashlib.sha256(x).hexdigest(),hashlib.sha256(y).hexdigest())

