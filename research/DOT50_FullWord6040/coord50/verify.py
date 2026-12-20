from pathlib import Path
import csv,json,hashlib,collections
root=Path(__file__).resolve().parent.parent
p=root/'coord50';report={}
for tag,romf in [('b20','stock25/b20/7951.bin'),('b25','stock25/b25/7951.bin'),('cfaf','temp_audit/7951.bin')]:
 rom=(root/romf).read_bytes()
 exact={0xe4ff:'b301d84438',0xe504:'c701406038',0xe509:'c701406038',0xe61d:'b301d94442',0xe622:'c701406042',0xe627:'c701406042'}
 for a,s in exact.items():assert rom[a-0x8000:a-0x8000+len(bytes.fromhex(s))]==bytes.fromhex(s)
 d=root/'coord49'/(tag+'_full')
 with (d/'bus.csv').open() as f:
  w=[r for r in csv.DictReader(f,delimiter=';') if r['rw']=='W' and r['address_hex']=='6040' and r['pc_hex'] in ('e504','e509','e622','e627')]
 with (d/'exchange.csv').open() as f:
  frames=[r for r in csv.DictReader(f,delimiter=';') if r['length']=='5']
 assert len(w)==4*len(frames)
 allrows=[]
 for i,fr in enumerate(frames):
  seq=w[4*i:4*i+4];assert [v['pc_hex'] for v in seq]==['e504','e509','e622','e627']
  times=[int(v['cycles']) for v in seq];values=[int(v['byte_hex'],16) for v in seq];assert values[0]==values[1] and values[2]==values[3]
  assert times==sorted(times) and len(set(times))==4
  word=values[0]+256*values[2];data=bytes.fromhex(fr['data_hex'])
  assert data[3:5]==bytes([values[0],values[2]]) and word==int(fr['ram44d8'])==int(fr['word_le_raw'])
  allrows.append(dict(frame=i,cycle_low=times[0],cycle_high=times[2],low=values[0],high=values[2],reassembled=word,word44D8=fr['ram44d8'],gap_cycles=times[2]-times[0]))
 with (p/(tag+'.complete_word.csv')).open('w') as f:
  cw=csv.DictWriter(f,fieldnames=list(allrows[0]));cw.writeheader();cw.writerows(allrows)
 report[tag]=dict(frames=len(frames),paired_writes=len(w),mismatches=0,low_high_gap_min=min(x['gap_cycles'] for x in allrows),low_high_gap_max=max(x['gap_cycles'] for x in allrows),word_min=min(x['reassembled'] for x in allrows),word_max=max(x['reassembled'] for x in allrows),sha256_bus=hashlib.sha256((d/'bus.csv').read_bytes()).hexdigest(),sha256_exchange=hashlib.sha256((d/'exchange.csv').read_bytes()).hexdigest())
(p/'report.json').write_text(json.dumps(report,indent=2))
print(report)
