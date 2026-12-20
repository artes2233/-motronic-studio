import csv, collections, pathlib, re, hashlib, zipfile, bisect, sys
P=pathlib.Path; src=P('native'); base=P(sys.argv[1] if len(sys.argv)>1 else '/mnt/data/files/Motronic_405_CPU43_UART_NORML_Native_AB.zip'); z=zipfile.ZipFile(base); totals=collections.Counter(); clear=collections.Counter(); active=collections.Counter(); result=[]; matches=[]
with open('pending_writes.csv','w') as f:
 w=csv.writer(f); w.writerow(['scenario','cycle','pc','opcode3','old','new','mask','I_at_boundary','removed','removed_enabled'])
 for file in sorted(src.glob('*.stderr')):
  name=file.stem; audit=list(csv.DictReader(open(src/name/'audit.csv'))); cycles=[int(r['cycle']) for r in audit]; assert cycles==sorted(cycles); count=0
  for l in file.open():
   if not l.startswith('PENDWRITE,'):continue
   _,cy,pc,a,b,c,old,new,m=l.strip().split(','); cy=int(cy); key=(pc,a+b+c); idx=bisect.bisect_right(cycles,cy)-1; I=int(audit[idx]['new_I']) if idx>=0 else 0; rm=int(old,16)&~int(new,16); en=rm&int(m,16) if I else 0
   totals[key]+=1;clear[key]+=bool(rm);active[key]+=bool(en);count+=1;w.writerow([name,cy,pc,a+b+c,old,new,m,I,f'{rm:02x}',f'{en:02x}'])
  stdout=(src/(name+'.stdout')).read_text(); steps=int(re.search(r'steps=(\d+)',stdout)[1]); n=0
  for p in sorted((src/name).iterdir()):
   oldname=name+'_original/'+p.name
   if oldname not in z.namelist():continue
   h=hashlib.sha256(p.read_bytes()).hexdigest(); b=hashlib.sha256(z.read(oldname)).hexdigest();assert h==b,(name,p.name);matches.append((name,p.name,h));n+=1
  result.append((name,steps,count,n))
for fn,header,rows in [('pending_sites.csv',['pc','bytes','writes','cleared_bits_nonzero','cleared_enabled_global_I'],[(pc,op,totals[pc,op],clear[pc,op],active[pc,op]) for pc,op in sorted(totals)]),('native_summary.csv',['scenario','steps','writes','baseline_matches'],result),('baseline_hashes.csv',['scenario','file','sha256'],matches)]:
 with open(fn,'w') as f:w=csv.writer(f);w.writerow(header);w.writerows(rows)
print('steps',sum(r[1] for r in result),'writes',sum(totals.values()),'clears',sum(clear.values()),'enabled_and_I',sum(active.values()),'matches',len(matches))
