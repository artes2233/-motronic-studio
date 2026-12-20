"""Audit existing exact-tau A/B transport. Consumer proof remains separate.

Usage: python3 -B verify_tau_overlay_coexist.py A B MAIN_SHA COMMIT_LEGACY INVERSE_LEGACY
A and B each hold main.cpp, scenario.csv, native.log and native/*.csv. Commit and
inverse come from independently verified simulated calibration journal, NOT from K-line.
RESULT=PASS_TRANSPORT_ONLY says nothing about hardware or the overlay consumer.
"""
import csv,hashlib,json,pathlib,re,sys
from bisect import bisect_right
from collections import defaultdict
da,db=map(pathlib.Path,sys.argv[1:3])
main_sha=sys.argv[3]
commit,undo=map(int,sys.argv[4:6]);assert 0<commit<undo
SAME_SCENARIO='306d3bc11431ead1c85ceb3a813e0368c287077817f6b89db7f0367bea18a6a5'
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def audit(D):
 A=D
 assert sha(D.parent/'main.cpp')==main_sha and sha(pathlib.Path('tau_cap127_idle_high_1711/scenario.csv'))==SAME_SCENARIO
 def q(p):
  with (A/p).open() as f:return list(csv.DictReader(f,delimiter=';'))
 def h(x):return int(x,16)
 def inv(x):return [b^255 for b in x]
 state=(A/'summary.txt').read_text()
 assert all(re.search(r'(?:^|\s)'+re.escape(x)+r'(?:\s|$)',state) for x in
  ('status=client_done','ROM_check=PASS','software_resets=0','wd=0','overruns=0','collisions=0','HSI_lost=0','UART_factor=43'))
 E=q('lifecycle.csv')
 def pick(k):
  return [r for r in E if r['event']==k]
 def ts(x):return int(x['cycle'])
 close,=pick('native_closed');arm,=pick('new_epoch_armed');wt=pick('native_wake')
 assert close['pc']=='26b0' and close['next']=='26b5' and close['command']=='6' and not h(close['c7_after'])&1
 assert [r['pc'] for r in pick('native_close_path')]==['26a6','26ad','22a9','22bd']
 assert len(wt)==2 and [x['generation'] for x in wt]==['1','2'] and [x['pc'] for x in wt]==['3048','3048']
 tc=ts(close);ta=ts(arm);tw=[ts(x) for x in wt]
 assert tw[0]<tc<ta<tw[1] and tc<193_000_000 and 8_000_000<=ta-tc<8_001_000
 assert all(h(x['cd'])<h(x['threshold'])==50 for x in wt)
 wave=[(int(r['cycle']),int(r['cell']),int(r['level'])) for r in q('wake_external.csv')]
 signal=[0]+[(0x10>>j)&1 for j in range(8)]+[1,1]
 assert len(wave)==12 and wave[0][0]>=tc and wave[0][1:]==(-1,1)
 assert wave[1][0]==ta+800000
 assert [(i,l) for _,i,l in wave[1:]]==list(enumerate(signal))
 assert all(t==wave[1][0]+1_600_000*i for t,i,l in wave[1:])
 assert wave[1][0]<tw[1]
 stop=0;cut_count=0;early_stop=0;early_center=0;late_after_tester=[];completed=[]
 W=q('wire.csv');S=q('serial.csv')
 reg=[r for r in S if r['addr']=='7']
 cuts={3*int(r['cycle']):r for r in S if r['addr']=='11' and r['pc']=='2eec' and r['busy_before']=='1'}
 completions={3*int(r['cycle']):r for r in S if r['addr']=='ff'}
 assert len(W)==len(reg)==1615
 assert len(cuts)+len(completions)==len(reg)
 for w,r in zip(W,reg):
  b=int(w['sent']);t=int(w['start']);recorded_cut=int(w['cut']);cut=recorded_cut
  assert (h(r['value']),3*int(r['cycle']),r['pc'],r['baud_before'],r['con_before'])==(b,t,'23e8','8013','11')
  assert (int(w['bit']),int(w['sample_stop']),w['idle_after_cut'],w['wire_result'])==(2560,t+23750,'1','OK')
  if not recorded_cut:
   # wire.csv is serialized after the tester's 25000tau frame, not the longer ECU frame.
   # An ECU mode transition between the two deadlines cannot change any tester center samples.
   extra=[q for q in cuts if t+25000<=q<t+25600]
   if extra:
    cut,=extra
    late_after_tester.append(dict(start_tau=t,tester_stop_center_tau=t+23750,
       tester_nominal_end_tau=t+25000,cut_tau=cut,ECU_ideal_end_tau=t+25600,byte=b))
   else:
    done,=[q for q in completions if t+25600<=q<t+25606]
    z=completions.pop(done);assert h(z['value'])==b and z['con_before']=='11'
    assert int(z['deadline'])==(t+25600+2)//3
    completed.append((t,done,b))
  if cut:
   assert t<cut<t+25600
   x=cuts.pop(cut);assert x['value']=='1b' and x['con_before']=='11' and int(x['deadline'])==(t+25600+2)//3
   cut_count+=1;early_stop+=int(cut<t+23040);early_center+=int(cut<t+23750)
  def level(i):
   x=(2*i+1)*1250
   if cut and t+x>=cut:return 1
   j=x//2560;return 0 if not j else (b>>(j-1))&1 if j<=8 else 1
  assert level(0)==0 and level(9)==1 and sum(level(i+1)<<i for i in range(8))==b==int(w['decoded'])
  stop+=1
 assert not cuts and not completions and cut_count+len(completed)==len(W)
 C=q('client.csv')
 tx=[r for r in C if r['event']=='TX'];rx=[r for r in C if r['event']=='RX']
 assert len(tx)==len(rx)==1610
 B=[h(r['data']) for r in tx];raw=[int(r['decoded']) for r in W]
 assert B==[h(r['data']) for r in rx] and all(r['bit9']=='0' for r in tx+rx)
 samples=defaultdict(list);ti=[];ri=[]
 for k,start,b,t,o,status,pending in csv.reader((A/'lattice.csv').open()):
  start,b,t,o,status,pending=map(int,(start,b,t,o,status,pending))
  if k=='sample':
   assert t==start+(0 if b==0 else (2*b+1)*1280) and 0<=o-t<6 and pending==0x1b
   samples[start].append((b,t,status))
  elif k=='RI':
   assert t==start+24320 and 0<=o-t<6 and status&64 and pending&64
   ri.append((start,b,o))
  elif k=='TI':
   assert t==start+21760 and o>=t and status&32 and pending&64
   ti.append((start,b,o-t))
  else:raise ValueError(k)
 assert [(a,b) for a,b,_ in ti]==[(int(r['start']),int(r['sent'])) for r in W]
 assert [(a,b) for a,b,_ in ri]==[(int(r['cycle']),h(r['data'])) for r in tx]
 assert len(samples)==len(rx) and [(b,o) for _,b,o in ri]==[(h(r['data']),3*int(r['cycle'])) for r in rx]
 for st,b,_ in ri:
  bits=[0]+[(b>>j)&1 for j in range(8)]+[0,1]
  assert [i for i,_,_ in samples[st]]==list(range(11))
  assert all(level==bits[(t-st)//2500] for _,t,level in samples[st])
  stop+=1
 assert stop==3225
 READ=[];PIN=[]
 for line in (D.parent/(D.name+'.log')).read_text().splitlines():
  a=line.split(',')
  if a[0]=='READ_WITNESS':
   _,t,g,pc,c,addr,v=a; READ.append((int(t)*3,int(g),h(pc),h(c),h(addr),h(v)))
  if a[0]=='WAKE_PIN_OBS':
   _,t,v=a;PIN.append((int(t),int(v)))
 pos=[t for t,_,_ in wave]
 def pin(t):
  i=bisect_right(pos,t)-1;return wave[max(0,i)][2]
 assert PIN and any(v&1==0 for _,v in PIN) and any(v&1==1 for _,v in PIN)
 assert all((v&1)==pin(t) or (v&1)==pin(t+60) for t,v in PIN)
 plan=[(1,6,0xfe,0xcd,0x2c5a,0xcd),(8,2,0xfb,0,None,None),(1,2,0xfe,0x842,0x2cb4,0x4642),
       (1,1,0xfe,0x8cf,0x2cb4,0x46cf),(1,1,0xfe,0xb6,0x2c5a,0xb6),(1,1,0xfe,0x9e,0x2c5a,0x9e)]
 snap=q('snapshot_read.csv')
 assert [r['epoch'] for r in snap]==['1']*127+['2']*6
 adc=[(3*int(x['cycle']),int(x['raw10'])) for x in q('adc_conversions.csv') if (x['pc'],x['command'])==('2b83','8')]
 wi=xi=si=0;ids=[];mem=af=0;prior=0;marker=[];early_adc=[]
 for g,n in [(1,127),(2,6)]:
  assert int(W[wi]['start'])>3*tw[g-1]
  assert raw[wi:wi+3]==[0x55,0,0x81] and B[xi]==0x7e;wi+=3;xi+=1
  ID=raw[wi:wi+raw[wi]+1];wi+=len(ID);ids.append(ID)
  assert ID[1:3]==[1,0xf6] and ID[-1]==3
  assert B[xi:xi+len(ID)-1]==inv(ID[:-1]);xi+=len(ID)-1
  for j in range(n):
   a=snap[si];si+=1;cmd,nbytes,kind,arg,pc,loc=plan[j%6];seq=2+j*2;v=[h(b) for b in a['data_hex'].split()]
   tend=int(a['response_cycle'])
   assert [h(a[k]) for k in ('seq','command','reply','address','parameter')]==[seq+1,cmd,kind,arg,nbytes if cmd==1 else 0]
   assert len(v)==nbytes
   req=[6,seq,1,nbytes,arg>>8,arg&255,3] if cmd==1 else [4,seq,8,0,3]
   ack=inv(req[:-1]);reply=[nbytes+3,seq+1,kind,*v,3]
   assert raw[wi:wi+len(ack)]==ack;wi+=len(ack)
   begin=int(W[wi]['start']);assert raw[wi:wi+len(reply)]==reply
   assert tend==int(W[wi+len(reply)-1]['start'])+25000;wi+=len(reply)
   expect=req+inv(reply[:-1]);assert B[xi:xi+len(expect)]==expect;xi+=len(expect)
   obs=[r[2:] for r in READ if r[1]==g and prior<r[0]<begin]
   if pc:
    assert obs==[(pc,cmd,loc+k,b) for k,b in enumerate(v)]
    mem+=len(obs)
   else:
    a0=256*v[0]+v[1]
    assert not obs and {v for t,v in adc if prior<t<begin}=={a0}
    af+=1
    if g==2:marker.append(a0)
    else:early_adc.append(a0)
   prior=tend
  if g==1:
   assert seq==254 and prior<3*tc
   assert raw[wi:wi+3]==[0xfc,0xff,0xf9] and B[xi:xi+4]==[3,0,6,3]
   assert 3*int(rx[xi+3]['cycle'])<3*tc
   wi+=3;xi+=4
   assert int(W[wi]['start'])>3*ta
 assert ids[0]==ids[1] and marker==[777] and 777 not in early_adc
 assert wi==len(W) and xi==len(tx) and si==len(snap) and mem==248 and af==22
 assert tw[0]<commit<undo<tc, (tw,commit,undo,tc)
 active=[i for i,a in enumerate(snap) if a['epoch']=='1' and 3*commit<int(a['response_cycle'])<3*undo]
 assert len(active)>=3,active
 return dict(preamble_ID=ids[0],modeled_steps=int(re.search(r'\bsteps=(\d+)',state).group(1)),
   tx_count=len(tx),ecu_count=len(W),responses=[127,6],active_epoch1_response_indices=active,
   native_cuts=cut_count,late_cut_count=len(late_after_tester),natural_completions=len(completed),
   early_stop=early_stop,early_center=early_center,stop_count=stop,close_legacy=tc,wakes=tw,
   native_mem_bytes=mem,native_adc=af,post_new_ID_ADC0=marker[0],
   prefix_wire=[r for r in W if int(r['start'])+25000<3*commit],
   prefix_tester=[r for r in tx if int(r['cycle'])<3*commit],
   prefix_rx_delivered=[r for r in rx if int(r['cycle'])<commit],
   prefix_snap=[r for r in snap if int(r['response_cycle'])<3*commit],
   max_epoch1_inter_reply_gap_tau=max(int(snap[i+1]['response_cycle'])-int(snap[i]['response_cycle']) for i in range(126)),
   active_tester_count=sum(3*commit<int(r['cycle'])<3*undo for r in tx),
   active_ecu_count=sum(3*commit<int(r['start'])<3*undo for r in W))
ra=audit(da);rb=audit(db)
assert ra['preamble_ID']==rb['preamble_ID']
counts={}
for k in ('prefix_wire','prefix_tester','prefix_rx_delivered','prefix_snap'):
 a=ra.pop(k);b=rb.pop(k);assert a==b,(k,len(a),len(b));counts[k]=len(a)
assert counts['prefix_snap']>=3
print(json.dumps(dict(status='PASS_TRANSPORT_ONLY',A=ra,B=rb,identical_prefix=counts,
 overlap=[commit,undo],model_only=True,independent_consumer_proof_required=True),indent=2))


