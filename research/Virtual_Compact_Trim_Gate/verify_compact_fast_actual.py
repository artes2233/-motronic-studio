"""Reconstruct stock compact telemetry from run logs, no VM or hardware activity."""
import csv,hashlib,json,re,sys
from pathlib import Path
from collections import Counter

D=Path(sys.argv[1])
C=D/'compact';I=D/'idle'
K=Path('tau_cap127_idle_high_1711/native')
pins={
 'stock25/b25/7951.bin':'57302f5be00760fae50a1a4e033a19ba7206b0709201f44d5e21f086f4536822',
 'temp_audit/mask.bin':'5923ed1baf97bf52dcd9b01f62e9414239412af846ad310ae63c539a473e61b8',
 'p05_tau/package/src/core58.inc':'677764b9568f6fba9cd00bd2acfce585ea232411d70e4f714c6082d4395bd856',
 str(D/'scenario.csv'):'343538fe8ca494390941bdf3cbb60a04b8ae86413467fb16e1028e5585e60ce4',
}
def h(x):return int(x,16)
def read(d,f):return list(csv.DictReader((d/f).open(),delimiter=';'))
for p,w in pins.items():assert hashlib.sha256(Path(p).read_bytes()).hexdigest()==w,p

m=Path('temp_audit/mask.bin').read_bytes()
def lit(a,s):
 b=bytes.fromhex(s);assert m[a-0x2000:a-0x2000+len(b)]==b,hex(a)
for a,s in {0x21C8:'99 06 07',0x21CD:'91 07 c6',0x21E9:'34 c6 bc',0x21EC:'33 c6 03',
        0x21F2:'20 6d',0x224E:'c3 23 08 45 1e',0x225C:'71 f7 c6',
        0x2261:'91 04 b9',0x228E:'91 20 c7',0x2297:'b2 78 07',
        0x2EC8:'a2 7b 78',0x2ECB:'b2 78 07',0x2ED4:'71 df c7'}.items():lit(a,s)

def state(p):
 l=(p/'summary.txt').read_text().splitlines()
 fields=dict(item.split('=') for item in l[0].split())
 pc={h(a):int(v) for a,v in (line.split(';') for line in l[1:])}
 assert all(fields[k]=='0' for k in ('software_resets','watchdog_resets','overrun','collision','hsi_lost')),(p,fields)
 return fields,pc
fp,X=state(C);fi,Y=state(I)
assert fp['status']=='four_complete' and fi['status']=='time_limit'
assert fp['ack']=='6' and fp['rx']=='7' and fp['bursts']=='4' and fp['uart_bytes']=='38'
assert fi['ack']==fi['rx']==fi['bursts']==fi['uart_bytes']=='0'
for p in (0x3048,0x26BC,0x282B,0x26D5,0x2730,0x8DF7):
 assert not X.get(p,0) and not Y.get(p,0),hex(p)
for p in (0x21CD,0x21F2,0x2261,0x228E,0x2297,0x2ECB,0x2ED4,0xE9AD):
 assert not Y.get(p,0),hex(p)
assert X.get(0x21CD)==1 and X.get(0x224E)==X.get(0x225C)==1
assert X.get(0x228E)==X.get(0x2297)==X.get(0x2ED4)==4 and X.get(0x2ECB)==28 and not X.get(0xE9AD,0)
ko={h(p):int(n) for p,n in csv.reader((K/'coverage.csv').open(),delimiter=';') if p!='pc_hex'}
assert ko.get(0x3048)==2 and ko.get(0x2EC5)==1615 and not ko.get(0x2ECB,0)
assert not (I/'uart.bin').read_bytes() and not read(I,'wire_in.csv')

signal=[6,1,1,1,0x44,0x72,3]
expected_ack=[x^255 for x in signal[:-1]]
sr=read(C,'serial.csv')
writes=[t for t in sr if h(t['addr'])==7]
complete=[t for t in sr if h(t['addr'])==0xFF]
uart=(C/'uart.bin').read_bytes()
assert len(writes)==len(complete)==len(uart)==38
assert [h(t['pc']) for t in writes[:6]]==[0x23e8]*6
assert [h(t['pc']) for t in writes[6:]]==([0x2297]+[0x2ecb]*7)*4
assert list(uart[:6])==expected_ack
assert list(uart)==[h(t['value']) for t in writes]==[h(t['value']) for t in complete]
prev=0
for j,(s,f) in enumerate(zip(writes,complete)):
 ws=int(s['cycle']); at=int(f['cycle']); d=int(f['deadline'])
 assert h(s['baud_before'])==h(f['baud_before'])==0x8000
 assert h(s['con_before'])==(0x13 if j<6 else 0x07)
 assert h(f['con_before'])&3==3 and f['busy_before']=='1'
 # tx_wait hands pending SBUF write to serializer when the previous byte completes.
 start=max(ws,prev)
 assert d-start==11*43 and 0<=at-d<2,(j,s,f,prev)
 prev=at

rx=read(C,'wire_in.csv')
assert not [r for r in rx if r['event']=='dropped']
tx=[r for r in rx if r['event']=='tx'];rxok=[r for r in rx if r['event']=='arrived']
samples=[r for r in rx if r['event']=='sample']
assert [int(r['value']) for r in tx]==[int(r['value']) for r in rxok]==signal and len(samples)==77
assert len(tx)==len(rxok)==7
for i,(q,r,v) in enumerate(zip(tx,rxok,signal)):
 ti=int(q['start_tau'])
 assert ti==int(r['start_tau']) and int(q['packet'])==int(r['packet'])==i+1
 if i==0:assert ti==6600000
 else:
  # Callback follows the containing guest step, not exact internal transmitter completion.
  # Bracket it by completion and the next native non-burst IRQ status/control dispatch.
  t0=int(complete[i-1]['cycle']);host=(ti-45600)//3
  nf=[int(z['cycle']) for z in read(C,'native.csv') if z['pc']=='2ec5' and z['next']=='2ed9' and int(z['cycle'])>=t0]
  assert (ti-45600)%3==0 and t0<=host<=min(nf),(i,t0,host,nf[:1])
 ss=[s for s in samples if int(s['packet'])==i+1]
 assert len(ss)==11
 for n,s in enumerate(ss):
  t=ti+n*128+(64 if n else 0)
  assert int(s['bit'])==n and int(s['start_tau'])==ti and int(s['due_tau'])==t
  assert 0<=int(s['observed_tau'])-t<6 and int(s['baud'])==0x8000 and int(s['con'])&0x0b==0x0b
  assert int(s['value'])==(0 if n in (0,9) else 1 if n==10 else v>>(n-1)&1)
 assert int(r['due_tau'])==ti+10*128+64 and int(r['observed_tau'])==int(ss[-1]['observed_tau'])

n=read(C,'native.csv')
def rows(pc):return [r for r in n if h(r['pc'])==pc]
entry,=rows(0x21CD);desc,=rows(0x224E);ready,=rows(0x225C)
assert h(entry['preC6'])&1==0 and h(entry['postC6'])&7==7 and not h(entry['postC7'])&1
assert h(desc['ddesc'])==0x4472 and h(ready['preC6'])&0x18==0x18 and h(ready['postC6'])&0x18==0x10
act=rows(0x228E);clr=rows(0x2ED4)
assert all(not h(r['preC7'])&0x20 and h(r['postC7'])&0x20 for r in act)
assert all(h(r['preC7'])&0x20 and not h(r['postC7'])&0x20 for r in clr)
assert not any(h(r['postC7'])&5 for r in n)
assert h(rows(0x2261)[0]['preB9'])&4==0 and h(rows(0x2261)[0]['postB9'])&4==4
assert all(h(r['preC6'])&0x18==0x10 for r in rows(0x21F2))

pbytes=rows(0x2297)+rows(0x2ECB);pbytes.sort(key=lambda r:int(r['cycle']))
addresses=[0x4472,0x4473,0x8e,0xd4,0xd0,0xca,0xd2,0xb6]
ts=[]
bursts=[]
for g in range(4):
 witnesses=pbytes[g*8:g*8+8];a=act[g];b=clr[g]
 payload=[h(z['value']) for z in witnesses]
 assert int(a['cycle'])<int(witnesses[0]['cycle'])<int(witnesses[-1]['cycle'])<int(b['cycle'])
 assert [h(r['source']) for r in witnesses]==addresses
 assert [h(r['ptr_after']) for r in witnesses]==list(range(0x450A,0x451A,2))
 assert payload==list(uart[6+g*8:14+g*8])
 # Read event occurs at instruction-entry boundary; SBUF write observer gives exact same native cycle.
 assert [int(r['cycle']) for r in witnesses]==[int(r['cycle']) for r in writes[6+g*8:14+g*8]]
 ts.append(int(witnesses[0]['cycle']))
 bursts.append(dict(payload_hex=bytes(payload).hex(),raw_sources=[f'{a:04x}' for a in addresses],
        first_write_legacy=ts[-1],native_extension_cleared_at_legacy=int(b['cycle'])))
result=dict(status='PASS_NATURAL_STOCK_COMPACT_MOD_ONLY',actual_stock_steps=int(fp['steps']),
    tx_model_rounded_bit_legacy=43,modeled_rx_bit_tau=128,whole_bursts=bursts,
    burst_intervals_legacy=[b-a for a,b in zip(ts,ts[1:])],native_ack_count=6,
    matched_idle_steps=int(fi['steps']),ordinary_KW71_prior=True,zero_C7_2_activation=True,
    no_physical=True,no_DME_calibration_write=True)
print(json.dumps(result,indent=2))


