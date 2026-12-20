#!/usr/bin/env python3
"""Read-only selected Motronic 405 display maps, keyed to unchanged KB42 and exact images."""
import csv, hashlib, json, sqlite3, sys
from pathlib import Path
K='c7a2a82471f0bb01a797fdd27fcc719f79846540e334f2a311bf00da130bfeb1'
P={
 'b20':(14,'e211d46693c03002f74ff6abf4e817d5052e3d758e60141bd312881912644c44','c053676df5c82a8d084a5dec119deadf9a15771b066439bd8436e756348f6d6c'),
 'b25':(15,'57302f5be00760fae50a1a4e033a19ba7206b0709201f44d5e21f086f4536822','8a66a9b5984ef0f79a7b38a7d8bd9180b3dfa950b55112ac276c201b238d35dd'),
 'cfaf':(16,'7eba438b820cc14dc31d2b2c44b36c021353f3b859ebb3239bb928cafa862f35','ab57205d6f4dac716a2dc6f1c28bd3bf0fe91cdb34cf1d52378fa4bcefada668'),
}
M={
 25:('fuel','b61_selected_raw','B6.1 selector 9A40; physical multiplier unproven'),
 26:('fuel','b60_set_raw','B6.0 set route to 9A55; physical enrichment unproven'),
 27:('fuel','b60_clear_raw','B6.0 clear route to 9A55; not physical VE or pulse width'),
 33:('fuel','cd_cb_fallback_raw','C312/C316->4663->44CC in verified path; no airflow/VE units'),
 47:('ignition','startup_selector_raw','A2A3/A2AA on B6.2; not crank angle'),
 55:('ignition','idle_related_selector_raw','A2B7 for B6.1 or C5.1 or B7.3; BB.4 may add second map'),
 57:('ignition','b60_set_raw','A2C5 primary nonstarter, nonidle B6.0 set; not degrees'),
 58:('ignition','b60_clear_raw','A2C2..A2D0 primary nonstarter, nonidle B6.0 clear; not degrees'),
 62:('ignition','445a_schedule_raw','A389/dwell-related WORD445A schedule; not coil dwell in time'),
 63:('d9','8286_branch_raw','B7AB selector; D9 producer input, not injection angle'),
 64:('d9','8288_branch_raw','B79B selector, D3 axis not D2; not injection angle'),
 65:('d9','828a_branch_raw','B7A2 selector; not injection angle'),
 66:('d9','828c_correction_raw','B7C6 correction, D4 raw; not deg or Celsius'),
 93:('idle','46d0_factor_raw','B872/B876 8x8 branch, B6.1 clear; not idle speed setpoint'),
}
def need(ok,what):
 if not ok: raise ValueError(what)
def digest(b): return hashlib.sha256(b).hexdigest()
def export(db,axis_dir):
 with db.open('rb') as f: need(hashlib.file_digest(f,'sha256').hexdigest()==K,'unexpected KB42 SHA256')
 con=sqlite3.connect(db.resolve().as_uri()+'?mode=ro&immutable=1',uri=True)
 out={'schema':'motronic405-map-preview/v1','kb42_sqlite_sha256':K,'physical_units':None,'write_capability':False,'variants':{}}
 for variant,(sid,expected,wsha) in P.items():
  label,ssha,rom=con.execute('SELECT name,sha256,content FROM sources WHERE id=?',(sid,)).fetchone()
  need(len(rom)==32768 and ssha==expected and digest(rom)==expected,('ROM identity',variant))
  witness=(axis_dir/f'{variant}.axes.csv').read_bytes()
  need(digest(witness)==wsha,('witness SHA256',variant))
  w={(int(r['table_cpu'],16),int(r['ordinal'])):r for r in csv.DictReader(witness.decode().splitlines())}
  def read(a,n):
   need(0x8000<=a<=65536-n,('address',a,n))
   return rom[a-0x8000:a-0x8000+n]
  def word(a): return int.from_bytes(read(a,2),'little')
  catalog=0xF8CE
  ptr=[word(catalog+2*i) for i in range(1,100)]
  need(word(catalog)==catalog and len(set(ptr))==99 and word(catalog+200)==0xFE0F,'catalog markers')
  maps=[]
  for mid,(family,key,note) in M.items():
   h,b,nx,ny,names,d,st=con.execute('SELECT header_file,body_file,nx,ny,axes,descriptors,status FROM maps WHERE id=?',(mid,)).fetchone()
   h+=0x8000;b+=0x8000
   need(ptr[mid-1]==h and st.startswith('descriptor_and_'),('catalog index',variant,mid))
   ds=[]
   for pc in [int(x,16) for x in d.split(',')]:
    raw=word(pc);slot=catalog+(raw&0x1FFE)
    vt=con.execute('SELECT table_cpu,mismatch,errors FROM map_tests WHERE descriptor=?',(pc,)).fetchone()
    need(word(slot)==h and vt==(h,0,0),('descriptor/VM evidence',variant,mid,pc))
    ds.append({'cpu':pc,'file':pc-0x8000,'raw_u16le':raw,'pointer_slot_cpu':slot})
   axes=[];cursor=h
   for ordinal,n in enumerate([nx]+([ny] if ny>1 else [])):
    part=read(cursor,2+n); raw=part[2:]; start=256-sum(raw)
    knots=[start+sum(raw[:i]) for i in range(n)]
    v=w[h,ordinal]
    need(part[1]==n and all(0<=z<=255 for z in knots),'axis bounds')
    need(v['pass']=='1' and int(v['axis_cpu'],16)==cursor and int(v['var'],16)==part[0] and int(v['points'])==n and list(map(int,v['breakpoints'].split()))==knots,'axes disagree with accepted native witness')
    axes.append({'register_raw_u8':part[0],'header_cpu':cursor,'header_file':cursor-0x8000,'knots_raw_u8':knots})
    cursor+=2+n
   need(cursor==b and b+nx*ny<=min(z for z in ptr+[catalog] if z>h),'body boundary')
   need(names.upper().split('/')==[f"{z['register_raw_u8']:02X}" for z in axes],'KB axis name disagrees')
   cells=read(b,nx*ny)
   maps.append(dict(id=mid,key=family+'.'+key,label_scope=note,header_cpu=h,header_file=h-0x8000,body_cpu=b,body_file=b-0x8000,axis_counts=[len(x['knots_raw_u8']) for x in axes],axes=axes,descriptors=ds,body_order='axis0_outer_axis1_inner',cells_raw_u8=list(cells),body_sha256=digest(cells)))
  out['variants'][variant]=dict(source_id=sid,source_name=label,rom_sha256=expected,axis_witness_sha256=wsha,factory_authenticated=False,map_previews=maps)
 con.close();return out
if __name__=='__main__':
 if len(sys.argv)!=3: sys.exit('usage: export_map_preview.py KB42.sqlite v28_axes_directory')
 print(json.dumps(export(Path(sys.argv[1]),Path(sys.argv[2])),ensure_ascii=False,separators=(',',':')))
