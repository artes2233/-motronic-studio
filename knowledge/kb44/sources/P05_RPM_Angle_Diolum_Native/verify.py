from pathlib import Path as P
from csv import DictReader
from collections import Counter
from decimal import Decimal
from bisect import bisect_right
import json,hashlib
def load(p):
 with p.open() as f:return list(DictReader(f,delimiter=';'))
def n(q,k):return int(q[k])
res={'diolum':{},'native':{}}
ct=Counter()
for v,a,b in [('DME31','0x00CD','0x00AE'),('DME31_R','0x00CF','0x00B0')]:
 prg=P('../diolum_dme31/'+v+'.prg').read_bytes()
 j=json.loads(P(v+'.meta.json').read_text())
 tab=next(t for t in j['tables'] if t['name']=='BETRIEBSWMATRIX')
 labs={r[0]:list(r[1:]) for r in tab['values']}
 assert labs['Motordrehzahl']==['RAM',a,'--','1','40','0','1/min']
 assert labs['ZW']==['RAM',b,'--','1','-0.75','78','Grad KW']
 p=prg[:160]+bytes(x^247 for x in prg[160:])
 matches={}
 for k,job in (('Motordrehzahl','STATUS_MOTORDREHZAHL'),('ZW','STATUS_ZUENDWINKEL')):
  row=('\0'.join([k,*labs[k]])+'\0').encode()
  off=p.find(row,tab['columnOffset'])
  assert off>0 and p.find(row,off+1)==-1
  z=P(v+'.'+job+'.asm').read_text()
  assert all(x in z for x in ['{$06.B,$00.B,$01.B,$02.B,$00.B,$00.B}', 'tabset "BetriebswMatrix"', 'move B0,S2[#$3]', 'move B1,#$0.B', 'fmul F1,F0','fadd F1,F0',f'ergr "{job}_WERT",F0'])
  ji=next(x for x in j['binaryJobs'] if x['name']==job)['offset']
  matches[k]={'row_offset':hex(off),'job_offset':hex(ji),'values':labs[k]}
 res['diolum'][v]={'matrix':hex(tab['columnOffset']),'sha256':hashlib.sha256(prg).hexdigest(),'metadata':j['metadata'],'definitions':matches}
srcmask=P('../temp_audit/mask.bin').read_bytes()
assert srcmask[0xf9a:0xfa1].hex()=='9b019080cdd303'
for name,rom in [('b20','../stock25/b20/7951.bin'),('b25','../stock25/b25/7951.bin'),('cfaf','../temp_audit/7951.bin')]:
 c=Counter()
 bb=P(rom).read_bytes()
 assert bb[0x6a18:0x6a1a]==bytes.fromhex('90 65')
 assert bb[0x607f:0x608e].hex()=='719fc539bc068b681840d1039140c5'
 assert bb[0x0090]==50
 assert bb[0x6745:0x6755].hex()=='c4ae3a5da0b03e643a3e4b015a443e3a'
 d=P('run-'+name);ref=P('ref-'+name)
 if ref.is_dir():
  for f in ref.iterdir():assert f.read_bytes()==(d/f.name).read_bytes(),f
  c['baseline_files']+=len(list(ref.iterdir()))
 su=(d/'summary.txt').read_text()
 assert all(x in su for x in ('status=client_done','software_resets=0','HSI_lost=0','HSI_late=0','overruns=0','collisions=0','ROM_check=PASS'))
 a=[q for q in load(d/'angle.csv') if q['pc']==q['exec'] and q['next'] in ('2c5d','e748','e74f','e755','bef0')]
 cb=[q for q in a if q['pc']=='2c5a']
 starts=load(d/'snapshot_read.csv'); assert len(starts)==24
 wa=load(d/'wire.csv'); ws=[n(w,'sample_stop') for w in wa]
 cooked=[];prev=0
 for i,q in enumerate(starts):
  addr=int(q['address'],16);kind='rpm' if i%3==1 else 'advance'
  assert addr==(0xcd if kind=='rpm' else 0xae) and int(q['command'],16)==1 and int(q['reply'],16)==0xfe
  pl=bytes(int(x,16) for x in q['data_hex'].split())
  seq=int(q['seq'],16); assert seq==3+2*i and len(pl)==2
  end=n(q,'response_cycle');j=bisect_right(ws,end)-1; w=wa[j-5:j+1]
  assert bytes(n(x,'decoded') for x in w)==bytes([5,seq,0xfe])+pl+b'\x03'
  it=[z for z in cb if prev<n(z,'cycle')<n(w[0],'start')]
  assert [(n(t,'r1e'),n(t,'dst_word')&255) for t in it]==[(addr,pl[0]),(addr+1,pl[1])],(name,kind,i,it)
  z=it[0]
  if kind=='advance':
   assert n(z,'ae')==pl[0]
   c['non_affine_neighbor_diff']+=int(pl[0]!=pl[1])
   cooked.append(dict(kind=kind,response=end,raw=pl[0],neighbor=pl[1],degree_display=str(Decimal(78)-Decimal('0.75')*pl[0])))
  else:
   assert n(z,'cd')==pl[0]
   cooked.append(dict(kind=kind,response=end,raw=pl[0],rpm_display=40*pl[0],reg4472=n(z,'4472'),rpm_scaled_inference=str(Decimal(n(z,'4472'))/4)))
  c[kind+'_wire_replies']+=1
  prev=end
 for q in a:
  if q['pc']=='e745':
   assert n(q,'ae_after')==n(q,'3a')&255
   c['native_RAE_stores']+=1
  if q['pc']=='e74f':
   assert n(q,'3e')==(160*n(q,'00b0')+n(q,'3a'))&65535
   assert n(q,'3a_after')==(n(q,'3e')-n(q,'445a'))&65535
   assert n(q,'3a')&255==n(q,'ae')
   c['native_paired_angle_raw_sites']+=1
  if q['pc']=='beeb':
   c['speed_pub_seen']+=1
 assert len(set(k['raw'] for k in cooked if k['kind']=='advance'))>=3
 res['native'][name]={'counts':c,'replies':cooked,'summary':su.splitlines()[0]}
 ct.update(c)
res['totals']=ct
res['calibration']={'cut Raw4472 nominal':26000,'raw gate':8000,'quantized_cut_display':(26000//160)*40,'cut_inferred_rpm':6500,'host_rpm_wake_gate':2000,'rae_formula':'78 - 0.75 * unsigned RAE','virtual_angle_step':'4 raw measures = 3 nominal synthetic degrees outside missing-tooth sector'}
P('report.json').write_text(json.dumps(res,indent=2,ensure_ascii=False)+'\n')
print(ct)
