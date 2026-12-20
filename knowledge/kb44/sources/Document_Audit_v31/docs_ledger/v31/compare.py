from pathlib import Path
import re,struct,csv,json,hashlib
p=Path(__file__).resolve().parent
root=p.parent.parent
s=(p/'8c7ed2ee.md').read_text(errors='replace')
current={'b20':root/'stock25/b20/7951.bin','b25':root/'stock25/b25/7951.bin','cfaf':root/'temp_audit/7951.bin'}
hist={}
for l in s.splitlines():
 if l.startswith('###') and 'idx' in l:
  m=re.search(r'0x([0-9A-Fa-f]{4}).*idx (\d+).*?(\d+)×(\d+)',l)
  if m: hist[int(m[2])]=(int(m[1],16)+0x8000,int(m[3]),int(m[4]))
  else: assert 'idx 95' in l
axes={}
for line in (p.parent/'v28/axis_inputs.txt').read_text().splitlines():
 a,n,m=line.split();axes.setdefault(int(a,16),[]).append((int(n),int(m)))
dtcs=[]
for l in s.splitlines():
 if re.match(r'^\| \d+ \| `0x6B[0-9A-F]{2}`',l):
  cols=l.split('|');i=int(cols[1]);key=int(re.search(r'\d+',cols[3])[0]);flag=16 if 'Да' in cols[4] else 0;blink=re.search(r'`(\d{4})`',cols[5])[1];dtcs.append((i,key,flag,blink))
assert len(dtcs)==38
maf=[]
for l in s.splitlines()[:35]:
 if re.match(r'^\| \d+ \|',l):
  cols=l.split('|');maf.append((int(cols[1]),int(cols[3])))
assert len(maf)==21
summary={}
with (p/'historical_maps.csv').open('w') as fm,(p/'historical_dtc.csv').open('w') as fd,(p/'historical_maf.csv').open('w') as ff:
 wm,wd,wf=csv.writer(fm),csv.writer(fd),csv.writer(ff)
 wm.writerow(['rom','historical_idx','historical_cpu','current_cpu','historical_shape','known_shapes','same_pointer','same_shape','current_index_by_address'])
 wd.writerow(['rom','index','old_id','actual_id','old_flag','actual_flag','old_printed','actual_raw_bytes','actual_LE_hex','id_match','flag_match','raw_text_match'])
 wf.writerow(['rom','index','old_raw','current_raw','match'])
 for name,path in current.items():
  b=path.read_bytes();word=lambda a:struct.unpack_from('<H',b,a-0x8000)[0]
  assert word(0xf8ce)==0xf8ce
  pointers=[word(0xf8ce+2*i) for i in range(1,100)]
  assert len(set(pointers))==99 and word(0xf8ce+2*100)==0xfe0f
  pm=sm=km=fl=bm=mm=0
  for i,(addr,n,m) in hist.items():
   new=pointers[i-1];shape=(n,m);actual=axes.get(new,[]);same_addr=(addr==new);same_shape=shape in actual
   pm+=same_addr;sm+=same_shape
   wm.writerow([name,i,f'{addr:04x}',f'{new:04x}',f'{n}x{m}','|'.join(f'{x}x{y}' for x,y in actual),int(same_addr),int(same_shape),pointers.index(addr)+1 if addr in pointers else 'ABSENT'])
  for i,k,f,old in dtcs:
   a=0xeb00+2*i;bl=0xeb50+2*i;key,flag=b[a-0x8000:a-0x8000+2];raw=b[bl-0x8000:bl-0x8000+2].hex();same=(key==k,flag==f,raw==old);km+=same[0];fl+=same[1];bm+=same[2]
   wd.writerow([name,i,k,key,f,flag,old,raw,f'{word(bl):04x}',*map(int,same)])
  for i,x in maf:
   y=word(0xebfc+2*i);mm+=x==y;wf.writerow([name,i,x,y,int(x==y)])
  summary[name]={'rom_sha256':hashlib.sha256(b).hexdigest(),'catalog_entries':99,'standard_descriptors':97,'historical_dim_headers':len(hist),'same_index_pointer':pm,'same_index_shape':sm,'dtc_key_match':km,'dtc_flag_match':fl,'dtc_raw_bytes_as_text_match':bm,'maf_sample_matches':mm,'maf_samples':len(maf)}
(p/'compare.json').write_text(json.dumps(summary,indent=2))
print(json.dumps(summary,indent=2))
