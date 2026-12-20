import pathlib,csv,sys,json,bisect,re
r=pathlib.Path(sys.argv[1] if len(sys.argv)>1 else '.')
def rows(path):
 with path.open() as f:return list(csv.DictReader(f,delimiter=';'))
def num(row,k):return int(row[k],16)
tests={}
tot=0; producer_total=0
for p in sorted((r/'capture').iterdir()):
 if not p.is_dir(): continue
 snap=rows(p/'snapshot_read.csv'); trace=rows(p/'speed.csv'); life=rows(p/'lifecycle.csv')
 wire=rows(p/'wire.csv'); ts=[int(w['sample_stop']) for w in wire]
 s=(p/'summary.txt').read_text()
 assert all(x in s for x in ('status=client_done','software_resets=0',' wd=0 ',' HSI_lost=0 ',' overruns=0 ',' collisions=0 ','ROM_check=PASS'))
 assert len(snap)==12 and [num(x,'command') for x in snap]==[3,8,7,9]*3
 assert [num(x,'seq') for x in snap]==[3,5,7,9,11,13,15,17,3,5,7,9]
 w=[x for x in life if x['event']=='wake_accepted']
 reject=[x for x in life if x['event']=='wake_RCD_gate' and x['generation']=='2']
 end=[x for x in life if x['event']=='closed'];assert len(w)==2 and len(end)==1
 assert all(x['pc']=='3048' and num(x,'cd')<50 for x in w) and end[0]['pc']=='26b0'
 assert all(x['pc']=='2fa1' and num(x,'cd')>=50 and int(x['cycle'])<int(w[-1]['cycle']) for x in reject)
 cmds={3:0x2d4e,8:0x2b51,7:0x2ad7,9:0x2ad7}; last=0; high=[]
 for f in snap:
  cy=int(f['response_cycle']); j=bisect.bisect_right(ts,cy)-1
  assert 0<=cy-int(wire[j]['start'])-10*int(wire[j]['bit'])<=240
  data=bytes(int(x,16) for x in f['data_hex'].split())
  wb=wire[j-len(data)-3:j+1]
  assert bytes(int(w['decoded']) for w in wb)==bytes([len(data)+3,num(f,'seq'),num(f,'reply')])+data+b'\3'
  cmd=num(f,'command')
  candidates=[x for x in trace if int(x['cycle'])>last and int(x['cycle'])<int(wb[0]['start']) and num(x,'pc')==cmds[cmd] and num(x,'cmd')==cmd]
  assert candidates,(p,cmd,cy)
  z=candidates[-1]
  assert num(z,'c7')&1
  if num(z,'cd')>=50:high.append([cmd,num(z,'cd'),num(z,'raw4472'),int(z['cycle']),cy])
  last=cy
 if p.name.endswith('_high') or p.name.endswith('_at'):
  assert {x[0] for x in high}==set(cmds), (p,high)
  assert reject
 else:assert not high and not reject, p
 if p.name.endswith('_at'):assert num(end[0],'cd')==50 and max(x[1] for x in high)==50
 if p.name.endswith('_near'):assert num(end[0],'cd')==49
 scale=rows(p/'scale.csv')
 n=0;nprod=0; pending=None
 for t in scale:
  if t['pc']=='beeb':
   assert num(t,'computed_cd')==min(255,num(t,'raw4472')//160)
   n+=1
  elif t['pc']=='e052':
   divisor=num(t,'divisor')
   value=num(t,'dividend_low')+65536*num(t,'dividend_high')
   assert divisor
   pending=min(65535,value//divisor)
  elif t['pc']=='e05b':
   assert pending is not None and num(t,'dividend_low')==pending, (p,t,pending)
   nprod+=1;pending=None
 tot+=n;producer_total+=nprod
 tests[p.name]={'instructions':int(re.search(r'steps=(\d+)',s)[1]),'high_valid_reads':high,
   'close_cd':num(end[0],'cd'),'new_wake_denials':len(reject),'accepted_wake_cycles':[int(x['cycle']) for x in w],
   'active_word_to_rcd':n,'active_long_producer_division':nprod}
for rom in ('b20','b25','cfaf'):
 t=(r/('rcd46_'+rom+'.csv')).read_text();assert t.endswith('65536 RCD cases PASS\n')
 d={int(a):int(b) for a,b,*_ in (x.split(';') for x in t.splitlines()[:-1])}
 assert all(d[k]==v for k,v in [(7840,49),(7999,49),(8000,50),(8159,50),(8160,51)])
assert len(tests)==8
print(json.dumps({'native_sessions':tests,'rcd_conversion_witnesses':tot,'long_producer_witnesses':producer_total,'isolated_formula_points':196608},indent=2))
