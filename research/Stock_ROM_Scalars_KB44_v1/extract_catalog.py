#!/usr/bin/env python3
"""Build a strictly static, digest-pinned catalogue of 51 stock ROM operand records."""
from __future__ import annotations
import argparse,collections,csv,hashlib,io,json,pathlib,re,sqlite3

ROOT=pathlib.Path(__file__).resolve().parent
DB_SHA='d95cf9e9c768a7a85798f5c9a89ca834870e6270599c196945c62e8862577909'
MASK='5923ed1baf97bf52dcd9b01f62e9414239412af846ad310ae63c539a473e61b8'
PROFILE={
 'b25':'57302f5be00760fae50a1a4e033a19ba7206b0709201f44d5e21f086f4536822',
 'b20':'e211d46693c03002f74ff6abf4e817d5052e3d758e60141bd312881912644c44',
 'cfaf':'7eba438b820cc14dc31d2b2c44b36c021353f3b859ebb3239bb928cafa862f35',
}
BASE_REGISTER={0x68:0xea00,0x6a:0xeafe}
# The exact stock opcodes at these sites. This is not a general disassembler.
WIDTH={0x9b:1,0xaf:1,0x7f:1,0xb3:1,0x77:1,0x7b:1,
       0x8f:2,0x4f:2,0x8b:2,0xa3:2,0x6b:2,0x67:2,0x47:2,0x6f:2}
# E085 is also printed as a full instruction in the pinned Native Fuel Cut Restore archive.
FUELCUT_FULL={0xe085:bytes.fromhex('8b 68 18 40')}
POINTER_ANCHORS=(0x2f67,0x2f6b,0x2f70,0x2f74,0x2f79,0x2f7d)
S=lambda x:hashlib.sha256(x).hexdigest()
J=lambda x:(json.dumps(x,ensure_ascii=False,sort_keys=False,indent=2,allow_nan=False)+'\n').encode('utf-8')
hex16=lambda v:f'{v:04X}'
def require(predicate,reason):
 if not predicate:raise ValueError(reason)
def stream_sha(p):
 h=hashlib.sha256()
 with p.open('rb') as f:
  for chunk in iter(lambda:f.read(2**20),b''):h.update(chunk)
 return h.hexdigest()
def pinned_rom(path,want,size):
 require(path.stat().st_size==size,'WRONG_ROM_SIZE')
 b=path.read_bytes();require(S(b)==want,'WRONG_PROFILE_SHA256');return b
def source_record(x):
 lib,sha,i,loc=x
 require(re.fullmatch(r'libfile_[a-f0-9_-]+',lib) is not None and re.fullmatch('[a-f0-9]{64}',sha) is not None,'SOURCE_IDENTITY')
 result={'library_file_id':lib,'archive_sha256':sha,'locator':loc}
 if i is not None:result['kb44_source_id']=i
 return result
def render(db,roms,mask,manifest):
 sd={k:source_record(v) for k,v in manifest['sources'].items()}
 require(stream_sha(db)==DB_SHA,'WRONG_KB44_SQLITE_SHA256')
 db_uri=db.resolve().as_uri()+'?mode=ro&immutable=1'
 con=sqlite3.connect(db_uri,uri=True)
 con.execute('PRAGMA query_only=ON')
 cols=(
 'SELECT k.map_id,k.header_cpu,k.body_cpu,k.record_kind,k.structural_status,k.semantic_status,k.evidence_json,'
 'm.name,m.category,m.header_file,m.body_file,m.source_id FROM kb31_catalog_reconciliation k JOIN maps m ON m.id=k.map_id '
 'WHERE k.record_kind=? ORDER BY k.body_cpu')
 rows=con.execute(cols,('scalar_not_in_structural_directory',)).fetchall()
 require(len(rows)==51 and len({item[2] for item in rows})==51,'SCALAR_CARDINALITY_51')
 for k,source in sd.items():
  if 'kb44_source_id' not in source:continue
  saved=con.execute('SELECT sha256 FROM sources WHERE id=?',(source['kb44_source_id'],)).fetchone()
  require(saved is not None and saved[0]==source['archive_sha256'],'KB44_SOURCE_IDENTITY_'+k)
 for pc in POINTER_ANCHORS:
  row=con.execute('SELECT bytes FROM instructions WHERE address=?',(pc,)).fetchone()
  require(row and mask[pc-0x2000:pc-0x2000+len(row[0])]==row[0],'MASK_POINTER_ANCHOR')
 profiles={}
 for n,b in roms.items():
  # The boot descriptor here uses high-byte-first pairs. It is NOT a calibration scalar.
  vector=b[0x7dd6:0x7dde]
  require(vector==bytes.fromhex('EA00 EAFE EBFA F8CE'),'STOCK_BOOT_DESCRIPTOR')
  profiles[n]={'profile_id':n,'rom_sha256':PROFILE[n],'mask_sha256':MASK,'rom_size_bytes':32768,
               'external_rom_cpu_base':32768,
               'provenance':'PROJECT_EXACT_ORIGINAL_REFERENCE_NOT_FACTORY_AUTHENTICATION',
               'boot_bases_used':{'RW68':0xea00,'RW6A':0xeafe}}
 entries=[];types=collections.Counter();refs_verified=collections.Counter()
 role_level=collections.Counter();seen_ops=set();b20_diff=cfaf_diff=0
 expected_role_keys=set(manifest['roles'])
 for i,(legacy,head,addr,kind,struct,sem,ej,old_name,old_cat,p1,p2,old_sid) in enumerate(rows,1):
  require(head==addr==p1+0x8000==p2+0x8000 and 0<=p2<32768,'FILE_CPU_OFFSET_JOIN')
  require(old_sid==2 and sem=='PHYSICAL_LABEL_AND_UNITS_UNVERIFIED','ORIGINAL_STATIC_EVIDENCE_CLASS')
  ev=json.loads(ej)
  require(set(ev)==set(profiles),'THREE_PROFILE_EVIDENCE')
  b25_refs=ev['b25']['static_pc_refs']
  widths=set(); checked=[]; records_by_profile={}
  for n,b in roms.items():
   evidence=ev[n]; references=evidence['static_pc_refs']
   require(evidence['rom_sha256']==PROFILE[n] and evidence['absent_from_99_pointer_directory'] is True,'STATIC_PROFILE_SCOPE')
   require(references==b25_refs and references,'COMMON_STATIC_REFERENCE_SET')
   for ix,row in enumerate(references):
    pc=int(row['pc'],16); pref=bytes.fromhex(row['encoded_prefix']); base=int(row['base_register'],16)
    disp=int(row['displacement'],16)
    require(type(row['matches_prior_instruction_entry']) is bool and 0x8000<=pc and pc-0x8000+len(pref)<=len(b),'STATIC_PC_SCOPE')
    require(pref[1]&0xfe==base and base in BASE_REGISTER,'OPERAND_BASE_ENCODING')
    require(len(pref)==3+(pref[1]&1) and int.from_bytes(pref[2:],'little',signed=True)==disp,'OPERAND_OFFSET_ENCODING')
    require(BASE_REGISTER[base]+disp==addr,'EFFECTIVE_STOCK_ROM_ADDRESS')
    require(pref[0] in WIDTH and b[pc-0x8000:pc-0x8000+len(pref)]==pref,'REFERENCE_PREFIX_MISMATCH')
    refs_verified[n]+=1
    w=WIDTH[pref[0]]; widths.add(w);seen_ops.add(pref[0])
    primary=con.execute('SELECT bytes,assembly FROM instructions WHERE address=?',(pc,)).fetchone()
    require(row['matches_prior_instruction_entry']==bool(primary),'CONSISTENT_PRIOR_LISTING_STATE')
    if primary:
     full,asm=primary
     require(full.startswith(pref) and b[pc-0x8000:pc-0x8000+len(full)]==full,'FULL_INSTRUCTION_KB44_MISMATCH')
     kind_ref='KB44_instructions'
    elif pc in FUELCUT_FULL:
     full=FUELCUT_FULL[pc]; asm='CMP R40,18[R68]'
     require(full.startswith(pref) and b[pc-0x8000:pc-0x8000+len(full)]==full,'FULL_INSTRUCTION_FUELCUT_MISMATCH')
     kind_ref='Native_Fuel_Cut_Restore_README_line_12'
    else:
     z=con.execute('SELECT length,assembly FROM cfg_added_v15 WHERE address=?',(pc,)).fetchone()
     require(z is not None and z[0]==len(pref)+(2 if pref[0]==0x4f else 1),'FULL_CFG_LENGTH')
     size,asm=z;full=b[pc-0x8000:pc-0x8000+size]
     require(len(full)==size and full.startswith(pref) and full==roms['b25'][pc-0x8000:pc-0x8000+size],'FULL_INSTRUCTION_SHARED_BYTES')
     kind_ref='KB44_cfg_added_v15_length_and_per_ROM_bytes'
    if n=='b25':
     checked.append({'cpu_pc':pc,'cpu_pc_hex':hex16(pc),'base_register':f'RW{base:02X}',
                     'base_value':BASE_REGISTER[base],'displacement':disp,'read_width_bytes':w,
                     'instruction_bytes_hex':full.hex(),'decoded_assembly_evidence':asm.strip(),
                     'evidence_locator':kind_ref,'in_prior_KB44_instructions_table':row['matches_prior_instruction_entry'],
                     'all_three_profile_bytes_match':True})
  require(len(widths)==1,'MIXED_ACCESS_WIDTH')
  w=next(iter(widths)); types[w]+=1
  right=p2+w
  require(right<=32768,'INVALID_SCALAR_RANGE')
  for n,b in roms.items():
   bits=b[p2:right]
   records_by_profile[n]={'profile_id':n,'rom_sha256':PROFILE[n],'rom_bytes_hex':bits.hex(),
                          'raw_bits_unsigned':int.from_bytes(bits,'little'),'raw_verified':True,
                          'role_transfer_automatic':False}
  b25=records_by_profile['b25']
  b20_diff+=records_by_profile['b20']['rom_bytes_hex']!=b25['rom_bytes_hex']
  cfaf_diff+=records_by_profile['cfaf']['rom_bytes_hex']!=b25['rom_bytes_hex']
  key=hex16(addr); eid=f'm405.rom_scalar.{key.lower()}.w{w}'
  er={'id':eid,'stable_index':i,'cpu_address':addr,'cpu_address_hex':key,
      'file_offset':p2,'file_offset_hex':hex16(p2),'width_bytes':w,
      'endian':'little' if w==2 else 'not_applicable',
      'classification':'STATIC_INDEXED_OPERAND_OUTSIDE_MAP_DIRECTORY',
      'physical_unit':None,'physical_conversion':None,'measurement_channel':False,'editable':False,
      'role_verified_b25':False,'label':None,'role':None,'signedness_b25':None,'stock_raw_logic_formula':None,
      'studio_visibility':'audit_only','confidence':'EXACT_STOCK_BYTES_AND_STATIC_READER_ONLY',
      'kb44_source':{'table':'kb31_catalog_reconciliation','legacy_map_id':legacy,
                     'record_kind':kind,'structural_status':struct,
                     'original_label_status':sem,'legacy_source_id':old_sid,
                     'legacy_unverified_label':old_name,'legacy_unverified_group':old_cat},
      'static_reader_refs':checked,'variants':records_by_profile}
  if key in expected_role_keys:
   g,label,role,sign,level,ids,pcs,formula,tag=manifest['roles'][key]
   require(set(ids)<=set(sd) and pcs and {p['cpu_pc_hex'] for p in checked}&set(pcs),'ROLE_ANCHORS')
   er.update({'role_verified_b25':True,'label':label,'role':role,
      'signedness_b25':sign,'stock_raw_logic_formula':formula,'confidence':level,
      'studio_visibility':'featured' if tag=='featured' else 'known_stock_constants',
      'studio_group':g,'function_evidence':{'profile_id':'b25','code_pc_hex':pcs,'source_keys':ids}})
   if sign=='signed':
    er['variants']['b25']['signed_value_in_verified_role']=int.from_bytes(bytes.fromhex(b25['rom_bytes_hex']),'little',signed=True)
   elif sign is not None:
    require(sign=='unsigned','SIGN_ENUM')
   role_level[level]+=1
  if key=='EBBA':
   require(w==2 and len(checked)==1 and checked[0]['cpu_pc_hex']=='C32F','PACKED_OPERAND_ADDRESS')
   er['studio_visibility']='audit_only'
   er['classification']='TECHNICAL_PACKED_TWO_BYTES_NOT_ONE_HUMAN_CONSTANT'
   er['technical_notes']={'source':'KB44 instructions C32F / C334 / C339 / C33B',
     'role':'C32F читает пару; при CD ниже порога EBD5 C33B копирует младший байт в R49, иначе сохраняется старший. Упакованное целое в variants — не один параметр для пользователя.',
     'per_profile_pair_bytes':{n:list(bytes.fromhex(f['rom_bytes_hex'])) for n,f in records_by_profile.items()}}
   for pc in (0xc334,0xc339,0xc33b):
    z=con.execute('SELECT bytes FROM instructions WHERE address=?',(pc,)).fetchone()
    require(z and all(b[pc-0x8000:pc-0x8000+len(z[0])]==z[0] for b in roms.values()),'PACKED_BRANCH_BYTES')
  entries.append(er)
 require(set(types)=={1,2} and dict(types)=={1:32,2:19},'EXACT_WIDTH_COUNTS')
 require(dict(refs_verified)=={n:65 for n in PROFILE},'REF_COUNT')
 require(b20_diff==25 and cfaf_diff==0,'PROFILE_RAW_DIFFERENCES')
 require(len(seen_ops)==len(WIDTH),'ALL_EXPECTED_OPCODE_FAMILIES')
 require(sum(role_level.values())==len(expected_role_keys)==20,'CURATED_SCOPE')
 require(len({r['id'] for r in entries})==len(entries),'UNIQUE_STABLE_KEY')
 require(not any(r['physical_unit'] is not None or r['physical_conversion'] is not None or r['editable'] for r in entries),'NO_REAL_UNITS_OR_WRITE')
 con.close()
 return {'schema':'motronic405.stock_rom_scalar_evidence.v1','scope':'READ_ONLY_ROM_CATALOG_NOT_MAPS_NOT_TELEMETRY',
  'kb44_sqlite_sha256':DB_SHA,'sources':sd,'profiles':profiles,'primary_profile':'b25','empty_physical_calibration':True,
  'base_evidence':{'stock_boot_descriptor_cpu':64982,'stock_boot_descriptor_hex':'FDD6','file_offset':32214,
      'descriptor_byte_order':'high_byte_then_low_byte_not_scalar_endianness','descriptor_bytes_hex':'ea00eafeebfaf8ce',
      'separate_from_catalog':True,'source_keys':['m6','kb44'],'mask_origin_pc_hex':[hex16(x) for x in POINTER_ANCHORS]},
  'counts':{'kb44_structural_candidate_rows':51,'unique_cpu_addresses':51,
      'raw_verified_b25':51,'raw_verified_all_profiles':153,'raw_by_access_width':{'byte':32,'word':19},
      'verified_static_references_per_profile':dict(refs_verified),
      'b25_reader_proof_routes':dict(sorted(collections.Counter(y['evidence_locator'] for x in entries for y in x['static_reader_refs']).items())),
      'b25_function_roles_verified':len(expected_role_keys),'b25_role_confidence_split':dict(sorted(role_level.items())),
      'featured_b25':sum(r['studio_visibility']=='featured' for r in entries),
      'other_known_b25':sum(r['studio_visibility']=='known_stock_constants' for r in entries),
      'audit_only_b25':sum(r['studio_visibility']=='audit_only' for r in entries),
      'audit_only_technical_packed_records':1,'physical_units_proven':0,
      'b20_raw_values_different_from_b25':b20_diff,'cfaf_raw_values_different_from_b25':cfaf_diff},
  'import_contract':{'match_profile_fields':['rom_sha256','mask_sha256'],'match_join_fields':['id','profile_id','rom_sha256'],
      'default_stage':'READ_ONLY','default_views':['featured','known_stock_constants'],
      'never_route_to':['live_telemetry','write_controls','map_geometry'],
      'null_physical_unit':'не установлено; не подставлять RMS, мс, °C, %, AFR, kg/h либо rpm',
      'null_signedness':'семантика знака не установлена, raw_bits_unsigned только печать битов',
      'nonprimary_profiles':'Разрешается связывать только проверенные байты, адреса и ширину; B25 роль и signedness не наследуются автоматически.',
      'static_references':'Статическое совпадение ссылки не означает, что потребитель исполнился в текущем сеансе.'},
  'entries':entries}
def csv_for(cat):
 out=io.StringIO(newline='')
 fields=['id','stable_index','profile_id','rom_sha256','mask_sha256','cpu_address_hex','file_offset_hex','width_bytes','endian',
         'rom_bytes_hex','raw_bits_unsigned','signedness_for_verified_role','signed_value_for_verified_role',
         'label','role','role_verified','physical_unit','physical_conversion','raw_formula_if_b25','confidence','studio_visibility',
         'classification','kb44_legacy_map_id','static_reader_cpu_pcs','function_source_keys']
 w=csv.DictWriter(out,fieldnames=fields,lineterminator='\n');w.writeheader()
 for e in cat['entries']:
  for n,v in e['variants'].items():
   b25=n=='b25'; visible=b25 and e['role_verified_b25']
   w.writerow({'id':e['id'],'stable_index':e['stable_index'],'profile_id':n,'rom_sha256':v['rom_sha256'],'mask_sha256':MASK,
    **{k:e[k] for k in ('cpu_address_hex','file_offset_hex','width_bytes','endian','classification')},
    'rom_bytes_hex':v['rom_bytes_hex'],'raw_bits_unsigned':v['raw_bits_unsigned'],
    'signedness_for_verified_role':e['signedness_b25'] if visible else None,
    'signed_value_for_verified_role':v.get('signed_value_in_verified_role') if visible else None,
    'label':e['label'] if visible else None,'role':e['role'] if visible else None,'role_verified':visible,
    'physical_unit':None,'physical_conversion':None,'raw_formula_if_b25':e['stock_raw_logic_formula'] if visible else None,
    'confidence':e['confidence'] if visible else 'EXACT_STOCK_BYTES_AND_STATIC_READER_ONLY',
    'studio_visibility':e['studio_visibility'] if visible else 'audit_only','kb44_legacy_map_id':e['kb44_source']['legacy_map_id'],
    'static_reader_cpu_pcs':','.join(x['cpu_pc_hex'] for x in e['static_reader_refs']),
    'function_source_keys':','.join(e['function_evidence']['source_keys']) if visible else None})
 return out.getvalue().encode('utf-8')
def main():
 a=argparse.ArgumentParser(description=__doc__)
 for role in ('kb44','b25','b20','cfaf','mask'):a.add_argument('--'+role,required=True,type=pathlib.Path)
 a.add_argument('--new-dir',type=pathlib.Path)
 p=a.parse_args()
 roms={n:pinned_rom(getattr(p,n),v,32768) for n,v in PROFILE.items()}
 mask=pinned_rom(p.mask,MASK,8192)
 manifest=json.loads((ROOT/'semantic_evidence.json').read_bytes())
 cat=render(p.kb44,roms,mask,manifest)
 j,v=J(cat),csv_for(cat)
 if p.new_dir:
  p.new_dir.mkdir(mode=0o700)
  for n,b in [('catalog.json',j),('catalog.csv',v)]:
   with (p.new_dir/n).open('xb') as f:f.write(b)
 else:
  require(len(list(csv.DictReader(v.decode('utf-8').splitlines())))==153,'CSV_PROFILE_JOIN')
 print(json.dumps({'counts':cat['counts'],'json_bytes':len(j),'json_sha256':S(j),'csv_bytes':len(v),'csv_sha256':S(v)},ensure_ascii=False))
if __name__=='__main__':main()

