from pathlib import Path
from hashlib import sha256
from collections import Counter
from statistics import median
import csv,json
p=Path(__file__).resolve().parent
root=p.parent
def load(f):return list(csv.DictReader(f.open(),delimiter=';'))
def hash(f):return sha256(f.read_bytes()).hexdigest()
rep={}
for k,rf in [('b20','stock25/b20/7951.bin'),('b25','stock25/b25/7951.bin'),('cfaf','temp_audit/7951.bin')]:
 d=p/k
 sr=p.parent/'coord49'/f'{k}_full'
 common={x.name for x in d.iterdir()}-{'mode_trace.csv','hso_commits.csv'}
 assert common=={x.name for x in sr.iterdir()}
 assert all(hash(d/x)==hash(sr/x) for x in common)
 stm=load(p/f'{k}.final.csv')
 assert len(stm)==2304
 suc=sum(x['w1']!='' for x in stm);skip=sum(x['initial_b87']=='1' for x in stm)
 assert all(int(x['polls'])==228 for x in stm if x['response_delay_clocks']=='-1' and x['initial_b87']=='0')
 assert any(x['initial_elapsed']=='30' and x['response_delay_clocks']=='0' and x['w1']!='' for x in stm)
 m=load(d/'mode_trace.csv')
 f=load(d/'exchange.csv');reg=[x for x in f if x['length']=='5'];recover=[x['data_hex'] for x in f if x['length']=='9']
 assert len(recover)==1 and len(reg)==sum(x['pc']=='e4ff' for x in m)==sum(x['pc']=='e61d' for x in m)
 assert all(x['raw0f6']=='0' for x in m if x['pc']=='e4ff')
 assert all(x['raw0f6']=='1' for x in m if x['pc']=='e61d')
 assert not {x['pc'] for x in m}&{'8fa8','e950'}
 assert not [x for x in m if int(x['before_b8'])&64 or int(x['after_b8'])&64]
 h=load(d/'hso_commits.csv');hc=Counter(x['pc'] for x in h)
 assert not set(hc)&{x['pc'] for x in m if x['pc'] in ('e3fc','e4d5','e4ff','e504','e61d','e622','e950')}
 b=(root/rf).read_bytes()
 assert b[0xeaf8-32768]==0x7c
 assert [i+32768 for i in range(len(b)) if b.startswith(bytes.fromhex('9140b8'),i)]==[0x8fa8]
 cuts=Counter(int(x['command_hex'],16)&0xf8 for x in reg)
 s=load(p/f'{k}.service.csv'); assert len(s)==22
 for r in s:
  value=int(r['source_word']);q=value//6
  assert int(r['quotient'])==q
  assert r['packet']==(bytes([0x55,0xaa,0x77,0xa,6,0x2f,q&255,q>>8,0]).hex() if r['initial_b86']=='1' else '')
 rep[k]={'original_sha':hash(root/rf),'stock_EAF8':'7c','normal_frames':len(reg),'native_R0F_polarity_low_high':[len(reg),len(reg)],'native_command_mode_hist':cuts,'native_9byte_recovery_frames':recover,'native_8FA8_hits':0,'native_E950_hits':0,'writer_HSO_commit_count':len(h),'hso_commit_pcs':hc,'native_HSO_trace_sha':hash(d/'hso_commits.csv'),'native_mode_trace_sha':hash(d/'mode_trace.csv'),'unchanged_artifacts':len(common),'isolated_timing_cases':len(stm),'isolated_success_timeout_presuppressed':[suc,2304-suc-skip,skip],'isolated_service_rows':len(s)}
(p/'report.json').write_text(json.dumps(rep,indent=2)+'\n')
for k,r in rep.items():print(k,r['normal_frames'],r['native_9byte_recovery_frames'],r['writer_HSO_commit_count'],r['isolated_success_timeout_presuppressed'])
