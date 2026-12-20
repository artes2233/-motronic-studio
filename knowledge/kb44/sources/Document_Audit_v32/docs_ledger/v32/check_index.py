import ctypes as C, hashlib, pathlib
a=C.CDLL('libarchive.so.13')
P=C.c_void_p
def bind(name, restype, *args):
 f=getattr(a,name); f.restype=restype; f.argtypes=args; return f
new=bind('archive_read_new',P); filt=bind('archive_read_support_filter_all',C.c_int,P); fmt=bind('archive_read_support_format_all',C.c_int,P)
op=bind('archive_read_open_filename',C.c_int,P,C.c_char_p,C.c_size_t); nxt=bind('archive_read_next_header',C.c_int,P,C.POINTER(P))
name=bind('archive_entry_pathname',C.c_char_p,P); data=bind('archive_read_data',C.c_ssize_t,P,P,C.c_size_t); free=bind('archive_read_free',C.c_int,P)

import csv,re
from urllib.parse import unquote
d=pathlib.Path(__file__).resolve().parent
index=(d/'2a40ec95.md').read_text(encoding='utf-8-sig')
pattern=re.compile(r'^## \[([^\]]+)\]\(<file:///([^>]+)>\)$')
prefix='D:/deepseekHarness/dme-toolbox/'
rows=[]
for line in index.splitlines():
 m=pattern.match(line)
 if m:
  label,url=m.groups(); url=unquote(url)
  target='deepseekHarness/dme-toolbox/'+url[len(prefix):] if url.startswith(prefix) else None
  rows.append(dict(label=label,target=target,refs=[]))
 if line.startswith('- '):
  term,ns=line[2:].split(' — ')
  rows[-1]['refs'] += [(term,int(n)) for n in ns.split(', ')]
needed={r['target'] for r in rows if r['target']}
sources={}
h=new();filt(h);fmt(h);assert op(h,b'rp_adapter.rar',65536)==0
while True:
 e=P(); status=nxt(h,C.byref(e))
 if status==1:break
 if status< -20: raise RuntimeError(status)
 path=name(e).decode('utf8','replace').replace('\\','/')
 if path not in needed:continue
 b=C.create_string_buffer(65536);chunks=[]
 while True:
  count=data(h,b,len(b))
  if count==0:break
  assert count>0
  chunks.append(b.raw[:count])
 v=b''.join(chunks);sources[path]=(hashlib.sha256(v).hexdigest(),v.decode('utf-8-sig','replace').splitlines())
free(h)
counts={}
def hit(s):
 counts[s]=counts.get(s,0)+1
 return s
with (d/'index_checks.csv').open('w',newline='',encoding='utf-8-sig') as f:
 w=csv.writer(f)
 w.writerow(['label','archive_path','source_sha256','term','line','status'])
 for r in rows:
  p=r['target']; s=sources.get(p)
  if not p:
   w.writerow([r['label'],'','','','',hit('OTHER_LOCAL_PATH_NOT_VERIFIED')]);continue
  if not s:
   w.writerow([r['label'],p,'','','',hit('MISSING_FROM_ARCHIVE')]);continue
  sha,lines=s
  w.writerow([r['label'],p,sha,'','',hit('RESOLVED')])
  for term,n in r['refs']:
   status='OUT_OF_RANGE' if n>len(lines) else 'EXACT_TERM_PRESENT' if term.casefold() in lines[n-1].casefold() else 'TERM_NOT_LITERAL'
   w.writerow([r['label'],p,sha,term,n,hit(status)])
print('linked headings',len(rows),'distinct exact archive paths',len(sources))
print(counts)
