import ctypes as C, hashlib, pathlib
a=C.CDLL('libarchive.so.13')
P=C.c_void_p
def bind(name, restype, *args):
 f=getattr(a,name); f.restype=restype; f.argtypes=args; return f
new=bind('archive_read_new',P); filt=bind('archive_read_support_filter_all',C.c_int,P); fmt=bind('archive_read_support_format_all',C.c_int,P)
op=bind('archive_read_open_filename',C.c_int,P,C.c_char_p,C.c_size_t); nxt=bind('archive_read_next_header',C.c_int,P,C.POINTER(P))
name=bind('archive_entry_pathname',C.c_char_p,P); data=bind('archive_read_data',C.c_ssize_t,P,P,C.c_size_t); free=bind('archive_read_free',C.c_int,P)
wanted=('13b342da','6dc2b7a7','e30c0a67','215cfe60','f88adbdb','e28d2a81','41565c0a','98e7fe36','65d36004','200fa924')
for arc in ('K7951.rar','rp_adapter.rar'):
 h=new();filt(h);fmt(h); assert op(h,arc.encode(),65536)==0
 while True:
  e=P(); status=nxt(h,C.byref(e))
  if status==1: break
  if status< -20: raise RuntimeError((arc,status))
  n=name(e).decode('utf8','replace')
  if not n.lower().endswith('.md'): continue
  b=C.create_string_buffer(65536); chunks=[]
  while True:
   count=data(h,b,len(b))
   if count==0: break
   if count<0: raise RuntimeError((arc,n,count))
   chunks.append(b.raw[:count])
  v=b''.join(chunks);sha=hashlib.sha256(v).hexdigest()
  if sha.startswith(wanted):
   outfile=pathlib.Path('docs_ledger/v49')/(sha[:8]+'.md')
   outfile.write_bytes(v); print(arc,n,sha,len(v),len(v.splitlines()))
 free(h)
