import csv, pathlib, hashlib, sqlite3, collections, sys
root=pathlib.Path(sys.argv[1]); out=pathlib.Path(sys.argv[2]); db=pathlib.Path(sys.argv[3]); results=[]
for p in sorted(root.glob('*/exchange.csv')):
 rows=list(csv.DictReader(p.open(),delimiter=';')); frames=[r for r in rows if r['length']=='5']; bad=[]; counts=collections.Counter(); words=[]; intervals=[]
 for r in frames:
  b=bytes.fromhex(r['data_hex']); w=int.from_bytes(b[3:5],'little'); words.append(w); counts[b[2]&7]+=1
  if w!=int(r['ram44d8']) or w!=int(r['word_le_raw']) or b[2]!=int(r['command_hex'],16) or b[2]&7!=int(r['low3']):bad.append(r)
 for a,b in zip(frames,frames[1:]): intervals.append(int(b['ack_cycle'])-int(a['ack_cycle']))
 results.append(dict(scenario=p.parent.name,frames=len(frames),mismatches=len(bad),min_word=min(words),max_word=max(words),min_ack_delta=min(intervals),max_ack_delta=max(intervals),low3_counts=str(dict(sorted(counts.items()))),sha256=hashlib.sha256(p.read_bytes()).hexdigest()))
with (out/'frames.csv').open('w') as f:
 w=csv.DictWriter(f,fieldnames=results[0]);w.writeheader();w.writerows(results)
print(*results,sep='\n');print('total',sum(x['frames'] for x in results),'mismatches',sum(x['mismatches'] for x in results))
c=sqlite3.connect(f'file:{db}?mode=ro',uri=True);print('integrity',c.execute('pragma integrity_check').fetchall(),'foreign_key',c.execute('pragma foreign_key_check').fetchall())
