import pathlib,sys,csv,json,re,bisect
from decimal import Decimal as D
r=pathlib.Path(sys.argv[1] if len(sys.argv)>1 else '.')
def rows(f):
 with f.open() as x:return list(csv.DictReader(x,delimiter=';'))
def hh(x,k):return int(x[k],16)
report={}
for v in ('b20','b25','cfaf'):
 p=r/'capture'/v
 replies=rows(p/'snapshot_read.csv')
 obs=[]
 for l in (p/'reads.log').read_text().splitlines():
  k,t,pc,cd,d2,c7,cmd,a,val=l.split(',')
  obs.append((int(t),int(pc,16),int(cmd,16),int(a,16),int(val,16)))
 wire=rows(p/'wire.csv'); t=[int(w['sample_stop']) for w in wire]
 aa=rows(p/'adc_diag.csv')
 assert [hh(x,'command') for x in replies]==[1,3,1,3,8]*2
 assert [hh(x,'address') for x in replies]==[0xcd,0xcd,0xd2,0xd2,0]*2
 assert [hh(x,'seq') for x in replies]==list(range(3,23,2))
 prev=0; out=[]
 for f in replies:
  cmd=hh(f,'command'); reply=hh(f,'reply'); seq=hh(f,'seq'); a=hh(f,'address')
  assert reply=={1:0xfe,3:0xfd,8:0xfb}[cmd]
  pld=bytes(int(x,16) for x in f['data_hex'].split())
  assert len(pld)==2
  end=int(f['response_cycle']); j=bisect.bisect_right(t,end)-1
  assert 0<=end-int(wire[j]['start'])-10*int(wire[j]['bit'])<=240
  q=wire[j-5:j+1]
  assert bytes(int(w['decoded']) for w in q)==bytes([5,seq,reply])+pld+b'\3'
  begin=int(q[0]['start'])
  if cmd in (1,3):
   pc=0x2c5a if cmd==1 else 0x2d5a
   sub=[(ad,val) for c,z,g,ad,val in obs if prev<c<begin and g==cmd and z==pc]
   assert sub==[(a,pld[0]),(a+1,pld[1])],(f,sub)
   raw=pld[0]; label='rpm_display' if a==0xcd else 'load_display_ms'
   cooked=str(D(raw)*(40 if a==0xcd else D('0.05')))
  else:
   raw=int.from_bytes(pld,'big'); label='hlm_display_v'
   cooked=str(D(raw)*D('0.003175')+D('1.899'))
   assert any(prev<int(x['cycle'])<begin and int(x['raw10'])==raw for x in aa)
  prev=end
  out.append({'wire_cmd':cmd,'reply':reply,'address':a,'payload_hex':pld.hex(),'interpreted_by_diolum':raw,label:cooked})
 status=(p/'summary.txt').read_text()
 assert 'status=client_done' in status and 'software_resets=0' in status and 'overruns=0' in status and 'collisions=0' in status
 assert [x['interpreted_by_diolum'] for x in out if x['wire_cmd']==8]==[111,1023]
 for i in (0,2,5,7):assert out[i]['payload_hex']==out[i+1]['payload_hex']
 report[v]=out
print(json.dumps(report,indent=2))
