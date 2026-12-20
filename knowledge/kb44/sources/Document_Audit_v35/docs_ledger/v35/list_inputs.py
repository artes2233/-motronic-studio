import ctypes as C, hashlib, pathlib
a=C.CDLL('libarchive.so.13')
P=C.c_void_p
def bind(name, restype, *args):
 f=getattr(a,name); f.restype=restype; f.argtypes=args; return f
new=bind('archive_read_new',P); filt=bind('archive_read_support_filter_all',C.c_int,P); fmt=bind('archive_read_support_format_all',C.c_int,P)
op=bind('archive_read_open_filename',C.c_int,P,C.c_char_p,C.c_size_t); nxt=bind('archive_read_next_header',C.c_int,P,C.POINTER(P))
name=bind('archive_entry_pathname',C.c_char_p,P); data=bind('archive_read_data',C.c_ssize_t,P,P,C.c_size_t); free=bind('archive_read_free',C.c_int,P)
for arc in ('K7951.rar','rp_adapter.rar'):
 h=new();filt(h);fmt(h);assert op(h,arc.encode(),65536)==0
 while True:
  e=P();s=nxt(h,C.byref(e))
  if s==1:break
  if s< -20:raise RuntimeError((arc,s))
  n=name(e).decode('utf8','replace').replace('\\','/')
  if n.lower().endswith(('.rar','.7z','.zip','.pdf','.bin','.csv','.png','.py')) and any(v in n.lower() for v in ['mazda','dumper_fixed','m3_1','bus.png','maf405','rm_compare77','stock405','2400']):print(arc,n)
 free(h)
