#!/usr/bin/env python3
import bisect,csv,collections,hashlib,json,sys
from pathlib import Path
base,target=map(Path,sys.argv[1:])
def csvs(d,f):
    with (d/f).open() as x:return list(csv.DictReader(x,delimiter=';'))
def values(d,f,column,pc=None,cl='cycle',floor=36000000):
    return collections.Counter(r[column] for r in csvs(d,f) if int(r[cl])>=floor and (pc is None or pc==r['pc']))
def events(d):
    return [(int(t),k,int(i),int(v)) for t,k,i,v in (s.split(';') for s in (d/'scenario.csv').read_text().splitlines())]
a,b=events(base),events(target)
meta=json.loads((target/'phase_fixture.json').read_text());shift=meta['p23_only_shift_model_cycles']
assert shift in (240000,234286) and meta['native_exit_code']==0
assert [(t,k,i,v) for t,k,i,v in a if k!='P23']==[(t,k,i,v) for t,k,i,v in b if k!='P23']
ps=[(t,v) for t,k,i,v in b if k=='P23']
assert ps==[(t+shift if t else 0,v) for t,k,i,v in a if k=='P23'] and len(ps)==71
assert all(ps[i+1][0]-ps[i][0]==5000 for i in range(1,len(ps)-1,2))
s=(target/'summary.txt').read_text()
assert all(k in s for k in ('status=complete','ROM_check=PASS','resets=0','watchdog=0','HSI_lost=0','collisions=0','overruns=0'))
times=[t for t,v in ps];lv=[v for t,v in ps]
p=csvs(target,'cam_phase_native.csv')
sample=[r for r in p if r['actual_pc']=='e1c2']
assert sample
for r in sample:
    c=int(r['cycle']);v=lv[bisect.bisect_right(times,c)-1]
    assert int(r['p23_level'])==v and r['next']==('e1de' if v else 'e1c5'),r
start=next((r for r in p if r['actual_pc']=='e1cd' and int(r['after_a8'])&64 and not int(r['before_a8'])&64),None)
tail=[r for r in csvs(target,'trace.csv') if int(r['cycles'])>=36000000]
locked=sum(bool(int(r['A8'])&64) for r in tail)
assert all(not int(r['A8'])&64 for r in csvs(base,'trace.csv') if int(r['cycles'])>=36000000)
if start:
    assert int(start['before_a9'])==85 and int(start['after_a9'])==85
    print('Actual native phase acquisition (no forced state)',start)
else:print('No new verified phase acquisition')
print('E1C2 low/high native sample count',collections.Counter(r['p23_level'] for r in sample))
odd=[]
falls=[t for t,v in ps if v==0]
for r in sample:
 t=int(r['cycle']);g=((t-120000)*700)//(120*4000000)
 if g%2:
    edge=min(falls,key=lambda a:abs(a-t));odd.append(t-edge)
assert odd
print('Odd revolution E1C2 minus nearest low-going edge in model clocks:',len(odd),min(odd),max(odd))
if shift==240000:
 assert len(odd)==34 and (min(odd),max(odd))==(-3755,-2423)
 assert start is None and locked==0
for d in (base,target):
    suffix=[r for r in csvs(d,'trace.csv') if int(r['cycles'])>=36000000]
    print(d.name,'tail count',len(suffix),'native phase bit tail count',sum(bool(int(r['A8'])&64) for r in suffix),
          'A9',collections.Counter(r['A9'] for r in suffix),'B6',collections.Counter(r['B6'] for r in suffix),
          'W4472',collections.Counter(r['4472'] for r in suffix),'D0/D4',collections.Counter((r['D0'],r['D4']) for r in suffix))
    writes=[r for r in csvs(d,'bus_outputs.csv') if r['address']=='6041' and r['pc']=='ddeb' and int(r['cycle'])>=36000000]
    print(d.name,'original 6041 bytes (not physical coils)',collections.Counter(f"{int(r['byte']):02X}" for r in writes))
    frames=[r for r in csvs(d,'exchange.csv') if r['length']=='5' and int(r['ack_cycle'])>=36000000]
    assert frames and all(int(r['word_le_raw'])==int.from_bytes(bytes.fromhex(r['data_hex'])[-2:],'little') for r in frames)
    print(d.name,'raw board last',frames[-1]['data_hex'],'raw words',collections.Counter(r['word_le_raw'] for r in frames))
if start and locked==len(tail):
    print('PASS steady phase-locked model; no physical cam angle or injector pulse claim')
else:
    print('Valid non-conclusive treatment, cannot claim stable phase lock')

if shift==234286:
    assert start and int(start['cycle'])==2430584 and locked==len(tail)==751
    first=next(r for r in sample if r['p23_level']=='0')
    assert int(first['cycle'])==2430550
    assert collections.Counter(r['p23_level'] for r in sample)=={'0':34,'1':34}
    setters=[r for r in p if r['actual_pc']=='e1cd']
    assert len(setters)==34
    def masks(d):
        return {int(r['byte']) for r in csvs(d,'bus_outputs.csv')
                if r['address']=='6041' and r['pc']=='ddeb' and int(r['cycle'])>=36000000}
    assert masks(base)=={0xff,0xf6,0xed,0xdb}
    assert masks(target)=={0xff,0xfe,0xfd,0xfb,0xf7,0xef,0xdf}
    x,y=(csvs(d,'exchange.csv') for d in (base,target))
    assert len(x)==len(y)==208
    slot_edits=0;time_edits=0
    for a,b in zip(x,y):
        assert all(a[k]==b[k] for k in a if k not in ('ack_cycle','data_hex','command_hex','low3'))
        time_edits+=a['ack_cycle']!=b['ack_cycle']
        a0,b0=bytes.fromhex(a['data_hex']),bytes.fromhex(b['data_hex'])
        if a0!=b0:
            assert len(a0)==len(b0)==5 and a0[:2]==b0[:2] and a0[3:]==b0[3:]
            assert (a0[2]&~7)==(b0[2]&~7) and ((a0[2]&7)+3)%6==(b0[2]&7)
            slot_edits+=1
    assert (slot_edits,time_edits)==(206,186)
    print('Paired 6040 total',len(x),'slot-only byte changes',slot_edits,'ACK timing diffs',time_edits,
          'exact equal raw word in every paired frame')

