import csv,hashlib,json,zipfile
from pathlib import Path as P
from collections import Counter
def sha(b):return hashlib.sha256(b).hexdigest()
def read(p):
 with open(p,encoding='utf-8-sig') as f:return list(csv.DictReader(f))
def h(x):return int(x,16)
for f in P('.').glob('*.zip'):
 with zipfile.ZipFile(f) as z:assert z.testzip() is None
 print(f,sha(f.read_bytes()))
w=P('win')
files=(w/'SHA256SUMS.txt').read_text(encoding='utf-8-sig').splitlines()
for line in files:
 s,p=line.split(maxsplit=1);assert s==sha((w/p).read_bytes()),p
print('manifest',len(files))
rom=(w/'data/7951-stock.bin').read_bytes()
b=json.loads((w/'data/catalog.json').read_bytes())['variants']['b25']
assert sha(rom)==b['rom_sha256']=='57302f5be00760fae50a1a4e033a19ba7206b0709201f44d5e21f086f4536822'
idx=read(next(P().glob('*Index.csv')))
cross=read(next(P().glob('*Crosscheck.csv')))
assert len(idx)==len(b['maps'])==len(cross)==99
cells={}
for r,m,x in zip(idx,b['maps'],cross):
 a=h(r['data_start_cpu']);e=h(r['data_end_exclusive_cpu'])
 assert r['header_cpu']==x['header_b25']==m['header_cpu'] and m['body_cpu']==r['data_start_cpu']
 assert sha(rom[a-32768:e-32768])==m['body_sha256']==r['body_sha256']==x['body_b25_sha256']
 assert int(r['rows'])*int(r['columns'])==e-a
 for i in range(a,e):
  assert i not in cells
  cells[i]=(m['header_cpu'],*divmod(i-a,int(r['columns'])))
print('maps',len(idx),'bytes',len(cells),'axes',sum(len(m['axes']) for m in b['maps']))
for key in list(cross[0])[3:]:print(key,Counter(x[key] for x in cross))
calls=read('cases/multi_map_calls.csv')
for r in calls:assert idx[int(r['map_index'])-1]['header_cpu']==r['header_cpu'] and r['event_kind']=='ARCHIVE_MAP_CALL_NOT_CELL'
print('calls',Counter(r['header_cpu'] for r in calls))
corners=read('cases/F838_cells_and_decoys.csv')
for r in corners:
 i=h(r['cpu_addr'])
 assert cells[i]==('F838',int(r['row']),int(r['column'])) and rom[i-32768]==int(r['raw'])
 assert bool(r['tick'])==(r['event_kind']=='ARCHIVE_CELL_READ')
print('corners',Counter(r['event_kind'] for r in corners))
p=w/'verification/starter'
wire=read(p/'native-wire.csv');points=read(p/'live.csv')
for r in points:
 i=int(r['native_wire_line'])-2
 block=wire[i-5:i+1]
 rx=bytes(int(x['ecu_byte']) for x in block)
 assert all(x['epoch']==r['epoch'] and x['run_id']==r['run_id'] for x in block)
 assert block[-1]['tick']==r['response_tick'] and rx[0]==5 and rx[1]==int(r['sequence']) and rx[-1]==3
 assert all(int(x['host_byte'])==255-int(x['ecu_byte']) for x in block[:-1])
 ram=r['job'] in ['STATUS_MOTORDREHZAHL','STATUS_ZUENDWINKEL']
 assert rx[2]==(254 if ram else 251) and int(r['raw'])==(rx[3] if ram else int.from_bytes(rx[3:5],'big'))
print('wire joins',len(points),Counter(r['epoch'] for r in points),Counter(r['job'] for r in points))
model=read(p/'model.csv')
a=[float(r['model_rpm']) for r in model if int(r['native_applied_tick'])>=27200016]
print('model after starter',len(a),min(a),max(a))
