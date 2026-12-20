"""Independently prove two native epochs across the conservative seq00 CMD06 fence."""
import csv, json, pathlib, re, sys
from generate_cap127 import PINS,rows,scenario_low,scenario_high,sha,source
D=pathlib.Path(sys.argv[1]);refdata=json.loads((D/'inputs.json').read_text())
assert refdata['originals']==PINS and all(sha(p)==v for p,v in PINS.items())
assert source()==(D/'main.cpp').read_text() and sha(D/'main.cpp')==refdata['main']=='1777128d22b0550168b16bc2228e6d6b54770206917eab76e5713c4d882eec6a'
assert rows(D/'low.csv')==scenario_low() and rows(D/'high.csv')==scenario_high(refdata['high_warp_start'])
assert sha(D/'low.csv')==refdata['low'] and sha(D/'high.csv')==refdata['high']
assert [(r[0],r[1],r[2],r[3]) for r in rows(D/'low.csv') if r[0]<=refdata['high_warp_start']]==[r for r in rows(D/'high.csv') if r[0]<=refdata['high_warp_start']]
def read(p):
    with p.open() as f:return list(csv.DictReader(f,delimiter=';'))
def h(x):return int(x,16)
def inv(q):return [x^255 for x in q]
PLAN=((1,6,0xfe,0xcd,0x2c5a,0xcd),(8,2,0xfb,0,None,None),(1,2,0xfe,0x842,0x2cb4,0x4642),
      (1,1,0xfe,0x8cf,0x2cb4,0x46cf),(1,1,0xfe,0xb6,0x2c5a,0xb6),(1,1,0xfe,0x9e,0x2c5a,0x9e))
results={};prefix={}
for run in ('low','high'):
    A=D/run
    s=(A/'summary.txt').read_text()
    assert all(re.search(r'(?:^|\s)'+re.escape(x)+r'(?:$|\s)',s) for x in
        ('status=client_done','ROM_check=PASS','software_resets=0','wd=0','overruns=0','collisions=0','HSI_lost=0'))
    cycles=int(re.search(r'\bsteps=(\d+)',s).group(1))
    life=read(A/'lifecycle.csv')
    def pick(kind,n=None):
        return [q for q in life if q['event']==kind and (n is None or q['generation']==str(n))]
    def L(q):return int(q['cycle'])
    q=pick('cmd06_ETX_queued');closed=pick('native_closed');armed=pick('new_epoch_armed');wake=pick('native_wake')
    assert len(q)==len(closed)==len(armed)==1 and len(wake)==2
    q,closed,armed=q[0],closed[0],armed[0]
    assert [q['generation'],closed['generation'],armed['generation'],wake[0]['generation'],wake[1]['generation']]==['1','1','2','1','2']
    assert q['command']=='6' and closed['pc']=='26b0' and h(closed['c7_after'])&1==0
    assert L(wake[0])<L(q)<L(closed)<L(armed)<L(wake[1]) and 8_000_000<=L(armed)-L(closed)<8_001_000
    assert all(z['pc']=='3048' and h(z['cd'])<h(z['threshold'])==50 for z in wake)
    path=pick('native_close_path',1)
    assert [x['pc'] for x in path]==['26a6','26ad','22a9','22bd'] and all(L(q)<L(x)<L(closed) for x in path)
    gate=[x for x in pick('native_gate_reject',2) if L(armed)<=L(x)<L(wake[1])]
    assert all(x['pc']=='2fa1' and h(x['cd'])>=h(x['threshold'])==50 for x in gate)
    assert len(gate)>0 if run=='high' else not gate
    adc=[(int(z['cycle']),int(z['raw10'])) for z in read(A/'adc_conversions.csv') if z['pc']=='2b83' and z['command']=='8']
    readobs=[];sample={1:[],2:[]}
    for line in (D/(run+'.log')).read_text().splitlines():
        xs=line.split(',')
        if xs[0]=='READ_WITNESS':
            _,t,g,p,c,a,v=xs;readobs.append((int(t),int(g),h(p),h(c),h(a),h(v)))
        elif xs[0]=='WAKE_SAMPLE':
            _,t,g,i,v=xs;sample[int(g)].append((int(t),int(i),int(v)))
    for g,ws in sample.items():
        used=ws[:180];assert len(used)==180 and [i for _,i,_ in used]==list(range(180))
        assert [v for _,_,v in used]==[x for b in ([0]+[(0x10>>i)&1 for i in range(8)]) for x in [b]*20]
    assert sample[2][0][0]>=L(armed) and (not gate or sample[2][0][0]>L(gate[-1]))
    wire=read(A/'wire.csv')
    W=[]
    for z in wire:
        start,bit,cut,val,high=(int(z[k]) for k in ('start','bit','cut','sent','idle_after_cut'))
        def level(i):
            if cut and start+i*bit+bit//2>=cut:return high
            return 0 if i==0 else 1 if i==9 else (val>>(i-1))&1
        raw=sum(level(i)<<(i-1) for i in range(1,9))
        assert (level(0),level(9),raw,bit,z['wire_result'])==(0,1,int(z['decoded']),320,'OK')
        W.append(raw)
    client=read(A/'client.csv')
    tester=[(int(x['cycle']),h(x['data'])) for x in client if x['event']=='TX']
    received=[(int(x['cycle']),h(x['data'])) for x in client if x['event']=='RX']
    stops=[x for x in client if x['event']=='STOP']
    assert len(tester)==len(received)==len(stops)
    assert all(a==b and 0<s-t<3600 for (t,a),(s,b) in zip(tester,received))
    assert all(x['data']=='0' and x['bit9']=='1' for x in stops)
    T=[v for _,v in tester]
    ts=[int(x['start']) for x in wire]
    snap=read(A/'snapshot_read.csv')
    assert [int(z['epoch']) for z in snap]==[1]*127+[2]*6
    wi=tx=si=0; prev=0; wcount=af=0; ids=[];marker=[];last=[];low_captures=[]
    for g,limit in ((1,127),(2,6)):
        assert ts[wi]>L(wake[g-1])
        kw=W[wi:wi+3];wi+=3
        assert kw==[0x55,0,0x81] and T[tx]==0x7e;tx+=1
        idb=W[wi:wi+W[wi]+1];wi+=len(idb)
        assert idb[1:3]==[1,0xf6] and idb[-1]==3
        ids.append(idb)
        assert T[tx:tx+len(idb)-1]==inv(idb[:-1]);tx+=len(idb)-1
        for i in range(limit):
            cmd,n,typ,arg,pc,loc=PLAN[i%6]
            z=snap[si];si+=1
            t=int(z['response_cycle']);v=[h(k) for k in z['data_hex'].split()];seq=2+i*2
            assert seq>=2 and seq<=254 and len(v)==n
            assert [h(z[k]) for k in ('epoch','command','reply','address','parameter','seq')]==[g,cmd,typ,arg,n if cmd==1 else 0,seq+1]
            req=[6,seq,1,n,arg>>8,arg&255,3] if cmd==1 else [4,seq,8,0,3]
            rpl=[n+3,seq+1,typ,*v,3];ack=inv(req[:-1])
            assert W[wi:wi+len(ack)]==ack;wi+=len(ack);start=ts[wi]
            assert W[wi:wi+len(rpl)]==rpl and 0<=t-ts[wi+len(rpl)-1]-3200<=240;wi+=len(rpl)
            txpart=req+inv(rpl[:-1]);assert T[tx:tx+len(txpart)]==txpart;tx+=len(txpart)
            got=[q for q in readobs if prev<q[0]<start and q[1]==g]
            if pc is None:
                raw=v[0]*256+v[1];assert not got and {v for ac,v in adc if prev<ac<start}=={raw}
                af+=1
                if g==1:low_captures.append(raw)
                else:marker.append(raw)
            else:
                assert [x[2:] for x in got]==[(pc,cmd,loc+j,b) for j,b in enumerate(v)],(run,g,i,got)
                wcount+=len(got)
            if i+1==limit:last.append([seq,seq+1])
            prev=t
        if g==1:
            assert seq==254 and prev<L(q)
            request=[3,0,6,3]
            assert W[wi:wi+3]==inv(request[:-1]) and T[tx:tx+4]==request
            assert received[tx+3][0] < L(closed) and tester[tx+3][0]>=L(q)
            wi+=3;tx+=4
            assert ts[wi]>L(armed) and tester[tx][0]>L(armed)
            prefix[run]=(wire[:wi],tester[:tx])
    assert wi==len(W) and tx==len(T) and si==len(snap)
    assert ids[0]==ids[1] and last==[[254,255],[12,13]] and marker==[777] and 777 not in low_captures
    assert wcount==248 and af==22,(wcount,af)
    results[run]={'instructions':cycles,'received_frames':[127,6],'tester_tx':len(T),'ecu_tx':len(W),
     'native_mem_bytes':wcount,'adc_fb':af,'close_cycle':L(closed),'second_arm_cycle':L(armed),
     'close_cd':h(closed['cd']),'native_gate_rejects_after_arm':len(gate),'gate_codes':sorted({h(x['cd']) for x in gate}),
     'wake_cycles':[L(x) for x in wake],'fresh_adc0_RAW10_after_new_id':marker[0]}
assert prefix['low']==prefix['high'],'phases differ before verified native closure'
assert results['low']['close_cycle']==results['high']['close_cycle']==refdata['close_low_vm_cycles']
print(json.dumps({'status':'PASS','model_only':True,'cases':results},indent=2))
