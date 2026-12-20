"""Read-only independent audit of one private VM-only unchanged trim-byte store."""
import csv,hashlib,json,sys
from pathlib import Path

D=Path(sys.argv[1]);A=D/'control';B=D/'neutral_noop'
def h(x):return int(x,16)
def crc(p):return hashlib.sha256(Path(p).read_bytes()).hexdigest()
def read(d,f):return list(csv.DictReader((d/f).open(),delimiter=';'))
m=json.loads((D/'manifest.json').read_text())
assert m['mode']=='private_derivative_noop_not_tuning' and not m['hardware']
assert crc(D/'runner.cpp')==m['source_sha']=='9341b2457ebfa7d2c4b981019d3a8b045b88d60ec505353655114857511c35d2'
for p,w in m['pins'].items():assert crc(p)==w,p

Q=[6,1,1,1,0x43,4,3]
N=[8,3,2,0x53,1,0,2,0x80,3]
S=[0x4304,0x4473,0x8e,0xd4,0xd0,0xca,0xd2,0xb6]
init=[0x2313,*range(0x231b,0x234e,5)]
neutral=lambda a:0x1e if a==0x4303 else 0x80 if a<=0x4306 else 0

def run(P,no_op):
    l=(P/'summary.txt').read_text().splitlines()
    state=dict(x.split('=') for x in l[0].split())
    assert state['status']=='four_complete',l[0]
    assert all(state[k]=='0' for k in ('software_resets','watchdog_resets','overrun','collision','hsi_lost')),state
    assert [int(state[k]) for k in ('ack','bursts','noop_ack','rx','uart_bytes','readback_data_bytes','post_init_trim_writes')]==[6,4,8*no_op,7+9*no_op,38+8*no_op,32,no_op]
    settings=dict(x.split('=') for x in l[1].split())
    assert h(settings['selected_f8_byte_hex'])==0xfc and h(settings['final_r68_hex'])==0xea00
    assert not h(settings['final_4004_hex'])&4
    serial=read(P,'serial.csv');native=read(P,'native.csv');tlog=read(P,'trim.csv');rx=read(P,'wire_in.csv')
    rows=lambda pc:[r for r in native if h(r['pc'])==pc]
    assert not any(rows(pc) for pc in (0x3048,0x282b,0x2751,0x2779,0x278d,0x27d8,0x27f1,0x280a))
    assert rows(0x8df7) and all(h(r['preB9'])&4 for r in rows(0x8df7))
    assert all(not h(r['preC7'])&1 and not h(r['postC7'])&1 for r in native)
    w=[r for r in serial if r['addr']=='7'];f=[r for r in serial if r['addr']=='ff']
    out=(P/'uart.bin').read_bytes()
    assert len(w)==len(f)==len(out)==38+8*no_op
    assert list(out)==[h(r['value']) for r in w]==[h(r['value']) for r in f]
    txdata=[i for i,r in enumerate(w) if h(r['pc']) in (0x2297,0x2ecb)]
    txack=[i for i,r in enumerate(w) if h(r['pc'])==0x23e8]
    assert sorted(txdata+txack)==list(range(len(w))) and len(txdata)==32
    assert txack==list(range(6))+(list(range(22,30)) if no_op else [])
    assert [out[i] for i in txack]==[x^255 for x in Q[:-1]+(N[:-1] if no_op else [])]
    assert [h(w[i]['pc']) for i in txdata]==([0x2297]+7*[0x2ecb])*4
    prev=0
    for s,t in zip(w,f):
        ws=int(s['cycle']);at=int(t['cycle']);deadline=int(t['deadline'])
        assert h(s['baud_before'])==h(t['baud_before'])==0x8000
        assert h(s['con_before'])==(0x13 if s['pc']=='23e8' else 7)
        assert h(t['con_before'])&3==3 and t['busy_before']=='1'
        assert deadline-max(ws,prev)==473 and 0<=at-deadline<2
        prev=at
    assert not [r for r in rx if r['event']=='dropped']
    q=[r for r in rx if r['event']=='tx'];a=[r for r in rx if r['event']=='arrived']
    samples=[r for r in rx if r['event']=='sample']
    seq=Q+(N if no_op else [])
    assert len(q)==len(a)==len(seq) and len(samples)==11*len(seq)
    assert [int(r['value']) for r in q]==[int(r['value']) for r in a]==seq
    sync=txack[:6]+([21]+txack[6:] if no_op else [])
    assert len(sync)==len(seq)-1
    ready_observation_lag=[]
    for i,(u,result,value) in enumerate(zip(q,a,seq)):
        start=int(u['start_tau'])
        assert start==int(result['start_tau']) and int(u['packet'])==int(result['packet'])==i+1
        if i==0:
            assert start==6600000
        else:
            completion=int(f[sync[i-1]]['cycle']);o=(start-45600)//3
            z=[int(x['cycle']) for x in native if x['pc']=='2ec5' and x['next']=='2ed9' and int(x['cycle'])>=completion]
            assert (start-45600)%3==0 and completion<=o<=min(z),(P,i,completion,o,z[:1])
            ready_observation_lag.append(o-completion)
        ss=[r for r in samples if int(r['packet'])==i+1]
        assert len(ss)==11
        for n,s in enumerate(ss):
            t=start+128*n+(64 if n else 0)
            assert int(s['bit'])==n and int(s['start_tau'])==start and int(s['due_tau'])==t
            assert 0<=int(s['observed_tau'])-t<6 and int(s['con'])&0xb==0xb and int(s['baud'])==0x8000
            assert int(s['value'])==(0 if n in (0,9) else 1 if n==10 else value>>(n-1)&1)
        assert int(result['observed_tau'])==int(ss[-1]['observed_tau'])
    p=sorted(rows(0x2297)+rows(0x2ecb),key=lambda r:int(r['cycle']))
    assert len(p)==32 and len(rows(0x228e))==len(rows(0x2ed4))==4
    payload=[];starts=[]
    reads=[r for r in tlog if r['rw']=='R' and r['pc']=='2297' and r['address']=='4304']
    assert len(reads)==4 and all(r['value']=='80' for r in reads)
    for g in range(4):
        rs=p[g*8:g*8+8]
        assert [h(x['source']) for x in rs]==S
        assert [h(x['ptr_after']) for x in rs]==list(range(0x450a,0x451a,2))
        observed=[h(x['value']) for x in rs]
        assert observed==[out[i] for i in txdata[g*8:g*8+8]]
        assert observed[0]==0x80 and int(reads[g]['cycle'])==int(rs[0]['cycle'])
        assert [int(x['cycle']) for x in rs]==[int(w[i]['cycle']) for i in txdata[g*8:g*8+8]]
        z0,z1=rows(0x228e)[g],rows(0x2ed4)[g]
        assert int(z0['cycle'])<int(rs[0]['cycle'])<int(rs[-1]['cycle'])<int(z1['cycle'])
        payload.append(bytes(observed).hex());starts.append(int(rs[0]['cycle']))
    writes=[r for r in tlog if r['rw']=='W']
    assert [(h(x['pc']),h(x['address']),h(x['value'])) for x in writes[:12]]==[(p,a,neutral(a)) for p,a in zip(init,range(0x4303,0x430f))]
    assert len(writes)==12+no_op
    after=[]
    if no_op:
        good=[rows(p) for p in (0x26bc,0x26c3,0x26d5,0x26f4,0x271b,0x2725,0x2730)]
        assert all(len(x)==1 for x in good)
        xs=[x[0] for x in good];ft=[int(x['cycle']) for x in xs]
        assert ft==sorted(ft) and len(set(ft))==len(ft)
        assert h(xs[0]['raw4472'])>0 and xs[1]['next']=='26c9' and h(xs[1]['preC6'])&1
        assert xs[2]['next']=='26d8' and xs[2]['r21_pre']=='53' and xs[3]['next']=='26f7'
        assert xs[-1]['r1e_pre']=='4304' and xs[-1]['r21_pre']=='80'
        assert h(xs[-1]['preC7'])&4 and h(xs[-1]['preB9'])&4
        assert (writes[-1]['pc'],writes[-1]['address'],writes[-1]['value'])==('2730','4304','80')
        assert int(writes[-1]['cycle'])==ft[-1] and starts[1]<ft[-1]<starts[2]
        e=[r for r in rows(0x2bca) if int(r['cycle'])>ft[-1]]
        assert e and h(e[0]['internal_e2_pre'])==3 and h(e[0]['postC6'])&16
        assert all(h(rd['c7'])&4 for rd in reads[1:])
        after=[dict(pc=x['pc'],at=int(x['cycle'])) for x in xs]
    else:
        assert not rows(0x26bc) and not rows(0x2730)
    return (dict(steps=int(state['steps']),confirmed_bursts=payload,
                readback_first_bytes_legacy=starts,diagnostic_store_path=after,
                bounded_neutral_noop_request_only=no_op,
                rx_bits_verified=len(samples),tester_host_observation_lags=ready_observation_lag,
                initialized_neutral_writes=12,post_init_writes=len(writes)-12),
        w, f, out, q)

a,aw,af,ab,aq=run(A,False)
b,bw,bf,bb,bq=run(B,True)
assert aw[:22]==bw[:22] and af[:22]==bf[:22] and ab[:22]==bb[:22] and aq[:7]==bq[:7]
diff=[]
for i,(x,y) in enumerate(zip(a['confirmed_bursts'],b['confirmed_bursts']),1):
 for j,(m,n) in enumerate(zip(bytes.fromhex(x),bytes.fromhex(y))):
  if m!=n:diff.append((i,j,m,n))
assert diff and {d[1] for d in diff}=={2}
print(json.dumps(dict(status='PASS_PRIVATE_VIRTUAL_DERIVATIVE_NEUTRAL_NOOP_ONLY',
    difference_in_later_raw_counter_only=diff,
    observed_burst_gap_legacy_without_and_with_request=[
      t['readback_first_bytes_legacy'][2]-t['readback_first_bytes_legacy'][1] for t in (a,b)],
    identical_prefix_ecu_bytes=22,identical_prefix_external_request_bytes=7,
    a=a,b=b,no_test_of_non_neutral_effect=True,no_hardware=True,no_firmware_change=True),indent=2))


