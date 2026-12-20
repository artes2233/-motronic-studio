from pathlib import Path
import csv,json,re,collections
p=Path(__file__).resolve().parent
out={}
for name in ('b20','b25','cfaf'):
 with (p/(name+'.csv')).open() as f: rows=list(csv.DictReader(f))
 assert len(rows)==256
 for i,x in enumerate(rows):
  assert x['case']==str(i) and x['steps']=='18' and x['tx_steps']=='42'
  assert x['dest_ptr']=='4518' and x['descriptor_bytes']=='724473448e00d400d000ca00d200b600'
  assert x['guard_left']==x['guard_right']=='9c' and x['build_uart_bytes']==x['bus_events']=='0'
  assert x['tx_payload']==x['data_bytes'] and len(x['tx_payload'])==16 and x['rc7_after']=='1'
 assert len(set(r['tx_payload'] for r in rows))==256
 o=out[name]={"isolated_cases":len(rows),"payload_bytes":sum(len(x['tx_payload'])//2 for x in rows),"instructions":sum(int(x['steps'])+int(x['tx_steps']) for x in rows)}
 f=p/(name+'.loadtrace.csv')
 if f.is_file():
  sr=(p/(name+'.loadtrace.summary')).read_text()
  assert 'status=client_done' in sr and 'software_resets=0' in sr
  with f.open() as h: rt=list(csv.DictReader(h,delimiter=';'))
  o['runtime_instructions']=int(re.search(r'steps=(\d+)',sr)[1])
  o['r8e_change_pc']=collections.Counter(a['pc'] for a in rt if a['r8e_old']!=a['r8e_new'])
  o['d2_change_pc']=collections.Counter(a['pc'] for a in rt if a['d2_old']!=a['d2_new'])
  assert o['r8e_change_pc']['e1e6']==375 and o['r8e_change_pc']['e1ee']==75
  assert len(rt)>10
  for a in rt:
   if a['pc']=='e1e6': assert int(a['r8e_new'],16)==int(a['r8e_old'],16)+1
   if a['pc']=='e1ee': assert (int(a['r8e_old'],16), int(a['r8e_new'],16))==(6,0)
   if a["pc"]=="e1d0": assert (int(a["r8e_old"],16),int(a["r8e_new"],16))==(0,1)
   if a['pc']=='beb9':
    assert int(a['d2_new'],16)==(int(a['v44ce'],16)//50)&255
out['totals']={k:sum(v.get(k,0) for v in out.values()) for k in ('isolated_cases','payload_bytes','instructions','runtime_instructions')}
(p/'report.json').write_text(json.dumps(out,indent=2)+'\n')
print(json.dumps(out,indent=2))
