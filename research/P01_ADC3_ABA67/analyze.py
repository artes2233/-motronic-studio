import csv, hashlib,json,sys
from pathlib import Path
R=Path(__file__).resolve().parent
runs=('base','high','low'); fields=('4472','CD','457C','R8C','44D0','44CE','44D8','4006','4649','4526','4528')
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def read(p):
 with p.open() as f:return list(csv.DictReader(f,delimiter=';'))
def tick(x):return int(x['cycle'])
report={'task':'P01-ADC3-ABA67','status':'VERIFIED_VM (model only); VERIFIED_HOST (audit)','clock':'model cycles only','scope':'stock B25; fixed nominal 2000 rpm; synthetic HSI1/P23; ADC3 444 -> 650 or 250 -> 444; no UART client; MUX disabled','source_pins':{'ShareLog_RU_zip':'662a2bf73b80e5afe821ee211a8d9b92fd03738a3056d0a48afb1ffda3e93b57','B25_ROM':'57302f5be00760fae50a1a4e033a19ba7206b0709201f44d5e21f086f4536822','mask':'5923ed1baf97bf52dcd9b01f62e9414239412af846ad310ae63c539a473e61b8','runner':'d6569ae30fbcee48a554e03072b24498c88a0a41f5c2888953983a6a218c5c07','instrumented_runner':'94c05213b23ac2a539068c72569a5b8f6c2223f34a2ed75b06511905ad3d3c8e'},'runs':{},'frame_comparisons':{}}
frames={}; tapes={}
for name in runs:
 d=R/name; o=R/('obs_'+name); a=read(d/'adc_conversions.csv'); ram=read(o/'ram_access.csv'); trace=read(d/'trace.csv'); frames[name]=read(d/'exchange.csv'); adc=[x for x in a if int(x['command'])&7==3]; writes=[x for x in ram if x['address']=='463e' and x['access']=='W']; reads=[x for x in ram if x['address']=='463e' and x['access']=='R']; assert len(adc)==len(writes)==899
 assert all(tick(w)-tick(s)==328 and int(w['byte'])==int(s['raw10'])//4 and w['pc']=='dae4' and s['pc']=='dabe' for s,w in zip(adc,writes))
 # same run, latest write before read; no tick equality observed here
 for c in reads:
  q=[w for w in writes if tick(w)<tick(c)]; assert q and q[-1]['byte']==c['byte'] and c['pc']=='92ae'
 rec=[]
 for t in (18000000,27000000):
  s=next(x for x in adc if tick(x)>=t); w=next(x for x in writes if tick(x)>=tick(s)); c=next(x for x in reads if tick(x)>tick(w)); p=next(x for x in ram if x['pc']=='9348' and x['access']=='W' and x['address']=='4006' and tick(x)>=tick(c)); z=next(x for x in ram if x['pc']=='964f' and x['access']=='W' and x['address']=='4649' and tick(x)>=tick(p)); rec.append({'scheduled_tick':t,'sample':s,'publish':w,'consumer':c,'following_flag_store':p,'following_4649_store':z,'schedule_to_sample_ticks':tick(s)-t,'sample_to_publish_ticks':tick(w)-tick(s),'publish_to_first_later_consumer_ticks':tick(c)-tick(w)})
 q=trace[-1]; rec2={'summary':(d/'summary.txt').read_text().strip(),'trace_rows':len(trace),'adc3_samples':len(adc),'publish_count':len(writes),'consumer_count':len(reads),'ram_access_rows':len(ram),'boundaries':rec,'final_raw':{k:int(q[k]) for k in fields},'files':{p.name:sha(p) for p in sorted(d.iterdir()) if p.is_file()},'ram_access_sha':sha(o/'ram_access.csv')}
 for pc,addr in [('9378',0x4526),('937d',0x4528)]:
  w=[x for x in ram if x['pc']==pc and x['access']=='W' and int(x['address'],16) in (addr,addr+1)]; assert len(w)%2==0; pairs=list(zip(w[::2],w[1::2]));assert all(tick(x)==tick(y) and int(x['address'],16)==addr and int(y['address'],16)==addr+1 for x,y in pairs); rec2[f'{addr:04x}_stores']={'count':len(pairs),'last_tick':tick(pairs[-1][0]),'last_word':int(pairs[-1][0]['byte'])+256*int(pairs[-1][1]['byte'])}
 report['runs'][name]=rec2
 tapes[name]=[(x['cycle'],x['pc'],x['raw10']) for x in adc]
for name in ('high','low'):
 b=frames['base']; v=frames[name]; assert len(b)==len(v)==446
 assert all(x['length']==y['length'] and x['low3']==y['low3'] for x,y in zip(b,v)); idx=[i for i,(x,y) in enumerate(zip(b,v)) if x['data_hex']!=y['data_hex']]; assert sum(x['word_le_raw']!=y['word_le_raw'] for x,y in zip(b,v))==0
 report['frame_comparisons'][name]={'alignment':'ordinal, length and low3 equal; not identical clock ticks','all_frames':len(b),'five_byte_frames':sum(x['length']=='5' for x in b),'changed_payloads':len(idx),'changed_word_le_raw':0,'first_difference':{'index_zero_based':idx[0],'base':b[idx[0]],'variant':v[idx[0]]} if idx else None,'last_difference':{'index_zero_based':idx[-1],'base':b[idx[-1]],'variant':v[idx[-1]]} if idx else None,'max_ack_tick_offset':max(abs(int(x['ack_cycle'])-int(y['ack_cycle'])) for x,y in zip(b,v))}
report['limitations']=['No physical voltages or engine response established; ADC3 raw only.','Schedule tick is requested event time, not exact apply callback time; sample is model ADC start, not conversion completion.','RAM callback observes native byte accesses; order, not universal word atomicity. Later stores after consumer are temporal witnesses; no complete symbolic dependency proof.','Frame ordinal comparison is not a measured physical actuator pulse.','Baseline is a necessary control and may be byte-identical to previous archive; two changed-input cases are new in this cycle; observer repeats are not independent experimental conditions.','Finite 36M-tick horizon and one stock BIN.']
(R/'report.json').write_text(json.dumps(report,indent=2)+'\n');print('PASS 3 runs, 2697 ADC3 publication pairs,',sum(x['consumer_count'] for x in report['runs'].values()),'same-run latest-write reader matches; frame words equal')
