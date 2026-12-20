#!/usr/bin/env python3
"""Verify exact semantic overlay against prior source bytes, never execute native VM."""
import argparse, collections, copy, csv, gzip, hashlib, io, json, re, struct, sys, zipfile
from fractions import Fraction
from pathlib import Path

SZIP='2e112a4f3454f03960441e55ddf39c37d7ef152f1a9e4bb406947daff8af1e4f'
DELTA='08664b427b149193f8d59be4039662b78ef3d90428455120905b4d996978a8a4'
WITNESS='2b3a2e2ab062bc3fb5243a1d8f18465e5f86f2908a6356ae71dc150e18b8ce3d'
CATALOG='15c46538f3a0f9ddac892ad341e17bf49ec5a4355d49c46788faaa8ea9e76e41'
CATFILE='motronic_structural99_r1/catalog.json'
MAPS={
 'EEFC':('ARCHIVED_ISOLATED',2),'EF24':('ARCHIVED_ISOLATED',1),'EF60':('STOCK_STATIC_ONLY',1),
 'F0BB':('STATIC_AND_ISOLATED_SUMMARY',1),'F0DA':('STATIC_AND_ISOLATED_SUMMARY',1),
 'F0FC':('ARCHIVED_NATIVE',1),'F20A':('ARCHIVED_ISOLATED',1),'F3AB':('STATIC_AND_ISOLATED_SUMMARY',1),
 **{k:('ARCHIVED_NATIVE',1) for k in ('F321','F337','F351','F38F','F425','F838','F8B8','F8C4')}}
SOURCES={
 'v28':'Motronic_405_Document_Audit_v28.zip','v29':'Motronic_405_Document_Audit_v29.zip',
 'v40':'Motronic_405_Document_Audit_v40.zip','v47':'Motronic_405_Document_Audit_v47.zip',
 'dot54':'Motronic_405_DOT54_All99_Map_Descriptors.zip',
 'idle':'agent_idle/Motronic_405_Idle_Upstream_F838_44F0.zip',
 'ign':'agent_ignition_modes/Motronic_405_Native_Ignition_Modes_CAM.zip',
 'load':'Motronic_405_Load_to_F0FC_v1.zip'}
PROFILES={'b20':'stock25/b20/7951.bin','b25':'stock25/b25/7951.bin','cfaf':'temp_audit/7951.bin'}
COMMON_UNITS={'storage':'UINT8_RAW','physical':'UNKNOWN','physical_formula':None}
def need(ok,why):
    if not ok:raise ValueError(why)
def sha(b):return hashlib.sha256(b).hexdigest()
def j(b):return json.loads(b)
def dump(x):return (json.dumps(x,ensure_ascii=False,sort_keys=True,separators=(',',':'))+'\n').encode()
def read_pin(p,h):
    b=p.read_bytes();need(sha(b)==h,'UNTRUSTED_FILE '+p.name);return b
def word(rom,a):return struct.unpack_from('<H',rom,int(a,16)-0x8000)[0]
def exact_zip(src,path,package):
    blob=read_pin(src,SZIP)
    with zipfile.ZipFile(io.BytesIO(blob)) as z:
        ns=z.namelist();need(z.testzip() is None and len(ns)==len(set(ns))==9,'ZIP manifest or CRC')
        expected=set(ns)-{'SHA256SUMS.txt'}
        for ln in z.read('SHA256SUMS.txt').decode().splitlines():
            h,n=ln.split(maxsplit=1)
            need(n in expected and sha(z.read(n))==h and (path/n).read_bytes()==z.read(n),'PACKAGE_BYTES '+n)
            expected.remove(n)
        need(not expected,'missing manifest members')
        return {n:z.read(n) for n in package}
def fields(header,raw,sep):
    if header is None:return None
    h,v=list(csv.reader([header,raw],delimiter=sep,strict=True))
    need(len(h)==len(set(h))==len(v),'CSV_WITNESS_FIELDS')
    return dict(zip(h,v))

def originals(w,root):
    archives={k:read_pin(root/n,w['archives'][k]['sha256']) for k,n in SOURCES.items()}
    need(set(archives)==set(w['archives']),'ARCHIVE_ROLES')
    members={}
    for a,blob in archives.items():
        with zipfile.ZipFile(io.BytesIO(blob)) as z:
            for v in [f for f in w['files'].values() if f['archive_id']==a]:
                k=(a,v['member'])
                need(z.namelist().count(v['member'])==1,'ZIP_AMBIGUOUS_MEMBER')
                b=z.read(v['member'])
                xb=gzip.decompress(b) if v['encoding']=='GZIP_UTF8' else b
                need((sha(b),sha(xb))==(v['member_sha256'],v['text_sha256']),'MEMBER_BYTES')
                lines=xb.decode().splitlines()
                need(not v['header'] or lines[0]==v['header'],'CSV_WITNESS_HEADER')
                members[k]=lines
    rawrows={}
    locs=collections.Counter()
    for k,r in w['rows'].items():
        f=w['files'][r['file_id']]; ar=(f['archive_id'],f['member'])
        n=r['line']; actual=members[ar][n-1]
        need(n>=1 and actual==r['raw_line'] and sha(actual.encode())==r['line_sha256'],'VIRTUAL_ROW_MISMATCH '+k)
        locs[(*ar,n)]+=1
        rawrows[k]=fields(f['header'],actual,f['separator'])
    return archives,members,rawrows,{'sources':len(archives),'profile_file_bindings':len(w['files']),
          'unique_archive_members':len(members),'profile_row_bindings':len(rawrows),'unique_physical_lines':len(locs),
          'reused_lines':[{ 'archive':k[0], 'member':k[1], 'line':k[2], 'profile_bindings':n }
          for k,n in sorted(locs.items()) if n>1]}

def q(g,args):
    # Independent exact integer interpolation on named archived witnesses, not a sweep.
    def interval(a,x):
        if x<=a[0]:return 0,0,Fraction(0)
        if x>=a[-1]:return len(a)-1,len(a)-1,Fraction(0)
        for r in range(1,len(a)):
            if x<a[r]:return r-1,r,Fraction(x-a[r-1],a[r]-a[r-1])
        raise ValueError('axis')
    def mix(lo,hi,w):return lo+int((hi-lo)*w)
    nc=g['shape'][1];cells=g['cells_raw']
    i,j,uf=interval(g['axes'][0]['breakpoints_raw'],args[0])
    if len(args)==1:return mix(cells[i]*256,cells[j]*256,uf)
    v,w,vf=interval(g['axes'][1]['breakpoints_raw'],args[1])
    return mix(mix(cells[i*nc+v]*256,cells[i*nc+w]*256,vf),
               mix(cells[j*nc+v]*256,cells[j*nc+w]*256,vf),uf)

def by_header(xs):return {v['header_cpu']:v for v in xs}
def audit_profile(p,rom,d,wb,data,rows,members):
    gg=by_header(data['variants'][p]['maps']); ov=by_header(d['variants'][p]['maps'])
    need(len(gg)==len(ov)==99 and set(ov)==set(gg),'STRUCTURAL_ID_SET')
    need({a for a,v in ov.items() if v['uses']}==set(MAPS),'CONTEXUAL_SET')
    tally=collections.Counter()
    out={}
    for a,v in ov.items():
        g=gg[a]
        need(v['map_id']==g['id'] and v['index']==g['index'] and
             (v['header_cpu'],v['slot_cpu'],v['body_cpu'])==(g['header_cpu'],g['slot_cpu'],g['body_cpu']),
             'BY_ROM_ANCHOR')
        need(v['physical_label'] is None and v['units']==COMMON_UNITS and v['editable'] is False,'UNSUPPORTED_PHYSICAL_MEANING')
        if a not in MAPS:
            need(v['meaning_status']=='UNKNOWN' and not v['uses'] and v['raw_label_ru'] is None,'FALSE_KNOWLEDGE_FOR_UNKNOWN')
            continue
        need(v['meaning_status']=='CONTEXTUAL_RAW_USE' and type(v['raw_label_ru']) is str,'RAW_LABEL_SCOPE')
        level,count=MAPS[a]
        need(len(v['uses'])==count,'CARDINALITY_OF_CONTEXTUAL_USE')
        for u in v['uses']:
            want=u['evidence_level'];tally[want]+=1
            need(want==level,'UNSUPPORTED_PROOF_LEVEL')
            dw=word(rom,u['descriptor_cpu'])
            need(int(u['descriptor_word'],16)==dw and int(g['slot_cpu'],16)==0xf8ce+(dw&0x1ffe) and
                 word(rom,g['slot_cpu'])==int(a,16),'DESCRIPTOR_TO_EXACT_MAP')
            for op in u['opcodes']:
                x=int(op['pc'],16)-0x8000
                b=bytes.fromhex(op['bytes_hex'])
                need(rom[x:x+len(b)]==b and op['source_sha256']==sha(rom),'ACTUAL_OPCODE_BYTES')
            refs=u['witnesses']
            rs=[rows[k] for k in refs]
            for k in refs:
                sr=wb['rows'][k]
                need(wb['files'][sr['file_id']]['profile_id']==p and p+':'+u['id'] in sr['use_ids'],'USE_WITNESS_BINDING')
            if a=='EEFC':
                t='iat' if u['sink_pc']=='8C80' else 'ect';r=rs[0]
                val=q(g,[int(r['adc_'+t])])
                need(r['kind']=='1' and int(r['map_q'+t])==val and int(r['out_'+t])==val//256,'EEFC_DIGITAL_CLAMPED_PUBLICATION')
            elif a=='EF24':
                r=rs[0];val=q(g,[int(r['d4'])])
                need(int(r['actual_q8'])==int(r['expected_q8'])==val and
                     int(r['cd_at_or_below_to_97a8'])==val//256+1 and int(r['cd_above_to_979b'])==255-val//256 and r['errors']=='0','CONDITIONAL_CD_THRESHOLD')
            elif a=='EF60':
                need(refs==[] and u['effect']=='U8_TIMES_50' and rom[0x1643:0x164c].hex()=='5d32491cc301d2441c','STATIC_ONLY_44D2')
            elif a in ('F0BB','F0DA'):
                need(rs[0] is None and rs[1]['suite']=='map_and_product' and rs[1]['cases']=='896' and rs[1]['errors']=='0','NOT_CONTINUOUS_FOR_F0BB_F0DA')
            elif a=='F0FC':
                r=rs[0];cd,d2,d3=map(int,(r['cd'],r['d2'],r['d3']))
                y,z=q(g,[cd,d2]),q(g,[cd,d3]);q16=int(r['r1e'])
                need(r['pc']=='9a55' and int(r['next_pc'])==0x9a59 and int(r['b6'])&3==0 and
                     0<=q16<=65535 and 0<=y<=65535 and int(r['r48'])==y!=z and int(r['product_after'])==y*q16,'F0FC_D2_NOT_D3')
                sr=wb['rows'][refs[0]];ff=wb['files'][sr['file_id']]
                older=members[(ff['archive_id'],ff['member'])][sr['line']-2]
                h=fields(ff['header'],older,ff['separator'])
                need(h['pc']=='9a52' and int(h['next_pc'])==0x363d and int(h['r1a'])==0x8228 and
                     [h[k] for k in ('cd','d2','d3','b6')]==[r[k] for k in ('cd','d2','d3','b6')] and
                     int(h['cycle'])<int(r['cycle']),'F0FC_ADJACENT_ORIGINAL_LOOKUP')
                out['F0FC']={'CD':cd,'D2':d2,'D3':d3,'Q8.8':y,'D3_counterexample':z,'product':y*q16}
            elif a=='F20A':
                r,t=rs
                val=q(g,[int(r['cd']),int(r['cb'])])
                need(int(r['vm_q8'])==val and int(r['ram4663'])==val//256 and
                     t['r27']=='0' and t['stop_pc']=='c33e' and int(t['ram4663'])==q(g,[int(t['cd']),int(t['cb'])])//256,
                     'OLDER_ISOLATED_F20A_ONLY')
            elif a=='F3AB':
                need(rs[0]['table_cpu']=='f3ab' and rs[0]['errors']=='0' and rs[0]['cases']=='65536','ISOLATED_LOOKUP_SUMMARY_ONLY')
            elif a in ('F321','F337','F351','F38F','F425'):
                h,r=rs;raw=int(r['b49'])
                need(h['pc']==h['exec']=='a3da' and h['next']=='363d' and int(h['w1a'])==int(u['descriptor_cpu'],16) and
                     r['pc']==r['exec']=='a3e6' and r['next']=='a3e9' and 0<int(r['cycle'])-int(h['cycle'])<5000 and
                     int(r['w20'])==(int(h['w20'])+30)&65535 and int(r['w20_after'])==(int(r['w20'])-raw)&65535,'RAW_ACCUMULATOR_ONLY')
                regs=[y['source_reg'].lower() for y in g['axes']]
                if 'd4' in regs:
                    need('d4' not in h and 'd4' not in r and 'в этой RAW-трассе значения D4 нет' in u['condition'],'D4_NOT_NATIVE_INPUT_WITNESS')
                else:
                    need(q(g,[int(h[k]) for k in regs])//256==raw,'ACTUAL_TIMING_RAW_VALUE_NO_PHYSICAL_DEGREE')
            elif a=='F838':
                r,_=rs;sr=wb['rows'][refs[0]];ff=wb['files'][sr['file_id']]
                h=fields(ff['header'],members[(ff['archive_id'],ff['member'])][sr['line']-2],ff['separator'])
                need(g['shape']==[8,8] and g['views'][1]['shape']==[8,1] and g['views'][1]['body_cpu'] is None and
                     '8×1 не переопределён' in v['notes'][0] and '8×8' in u['sink'] and
                     h['pc']=='b86f' and h['next']=='b872' and r['pc']=='b880' and r['next']=='b885' and
                     int(r['b6'])&2==0 and int(h['b6'])&2==0 and int(r['r49'])==int(r['ram46d0_after'])==
                     q(g,[int(r['cd']),int(r['d2'])])//256,'F838_ONE_WITNESSED_VIEW_ONLY')
                out['F838']={'raw_write':int(r['ram46d0_after']),'structural_view':'8x8','alternate':'8x1_Unresolved'}
            else:
                # Existing sampled rows and storage width only, not another F8C4 sweep.
                h,r=rs;inp,outcol,consumer=('d4','w4622','a4cd') if a=='F8B8' else ('c9','r54','9361')
                val=q(g,[int(r[inp])])
                need(h['table'].upper()==a and h['errors']=='0' and r['pc']==consumer and int(r['r48'])==val and
                     int(r[outcol])==(val//256 if a=='F8B8' else val),'WIDTH_OF_NATIVE_SINK')
    need(tally=={'ARCHIVED_NATIVE':9,'ARCHIVED_ISOLATED':4,'STATIC_AND_ISOLATED_SUMMARY':3,'STOCK_STATIC_ONLY':1},'DISTINCT_LEVEL_COUNTS')
    return {'maps_with_context':16,'unknown_visible':83,'use_sites':dict(tally),'extra_witnesses':out}

def negatives(V,raw,dd,ww,roms,mask,ar):
    checks=[]
    def bad(name,fn,reason):
        try:fn()
        except V.EvidenceError as e:
            need(reason in str(e),name+' wrong error '+str(e));checks.append((name,str(e)))
        else:raise ValueError(name+' accepted')
    D=j(dd)
    L=lambda db=dd,wb=ww,r=roms['b25'],m=mask,h=DELTA,p='b25':V.load(raw,db,wb,r,m,trusted_delta_sha256=h,expected_profile=p)
    bad('B20_as_B25',lambda:L(r=roms['b20']),'ROM/profile')
    bad('CFAF_as_B25',lambda:L(r=roms['cfaf']),'ROM/profile')
    bad('wrong_mask_same_size',lambda:L(m=mask[:-1]+bytes([mask[-1]^1])),'wrong original mask')
    bad('caller_relabels_b25_as_b20',lambda:L(p='b20'),'ROM/profile')
    def mutate(label,a,update,why,repin=True):
        altered=copy.deepcopy(D);m=by_header(altered['variants']['b25']['maps'])[a];update(m)
        new=dump(altered);bad(label,lambda:L(db=new,h=sha(new) if repin else DELTA),why)
    mutate('physical_label_even_rehashed','F838',lambda m:m.update(physical_label='Lambda'),'unsupported label')
    mutate('editable_even_rehashed','F20A',lambda m:m.update(editable=True),'unsupported label')
    mutate('F838_one_axis_instead_of_two','F838',lambda m:m['uses'][0].update(axes=m['uses'][0]['axes'][:1]),'axes disagree')
    mutate('EF60_static_promoted_without_runtime_rows','EF60',lambda m:m['uses'][0].update(evidence_level='ARCHIVED_NATIVE'),'no evidence')
    mutate('same_profile_display_label_forgery_trusted_pin_fails','F0FC',lambda m:m.update(raw_label_ru='A forged label'), 'untrusted',False)
    # All self-hashes in a modified witness can be internally consistent without matching the original ZIP.
    bundle=j(ww)
    k=next(k for k,o in bundle['rows'].items() if 'load:b25:final_b25/' in k)
    row=bundle['rows'][k];cols=row['raw_line'].split(',');cols[-2]='21166'
    row['raw_line']=','.join(cols);row['line_sha256']=sha(row['raw_line'].encode())
    bad('source_excerpt_self_rehashed',lambda:V.verify_originals(dump(bundle),ar),'stale original row')
    return checks

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('project',type=Path);p.add_argument('release_dir',type=Path);p.add_argument('release_zip',type=Path)
    a=p.parse_args()
    path=a.release_dir.resolve()
    b=exact_zip(a.release_zip,path,('semantic_delta.json','witnesses.json'))
    d,w=b['semantic_delta.json'],b['witnesses.json']
    need((sha(d),sha(w))==(DELTA,WITNESS),'DELTA_AND_WITNESS_PINS')
    sys.path.insert(0,str(path))
    import semantic_loader as V
    need(Path(V.__file__).resolve()==path/'semantic_loader.py','LOADER_SOURCE')
    raw=read_pin(a.project/CATFILE,CATALOG)
    R={k:read_pin(a.project/n,V.ROM_PINS[k]) for k,n in PROFILES.items()}
    mask=read_pin(a.project/'temp_audit/mask.bin',V.MASK_SHA)
    ar,src,rows,counts=originals(j(w),a.project)
    v=V.verify_originals(w,ar)
    need(v=={'source_archives':8,'members':45,'exact_excerpt_lines':72} and
         (counts['unique_archive_members'],counts['unique_physical_lines'])==(41,68),'ARCHIVE_COUNTS_DISTINCTION')
    profiles={}
    for k,r in R.items():
        L=V.load(raw,d,w,r,mask,trusted_delta_sha256=DELTA,expected_profile=k)
        need(L['editable'] is False and L['rom_sha256']==sha(r),'READ_ONLY_PROFILE')
        profiles[k]=audit_profile(k,r,j(d),j(w),j(raw),rows,src)
    cases=negatives(V,raw,d,w,R,mask,ar)
    print(json.dumps({'status':'PASS','scope':'SEMANTIC_OVERLAY_ARCHIVED_WITNESSES_ONLY_NO_GEOMETRY_SWEEP',
       'release_sha256':SZIP,'sources':counts,'profiles':profiles,'contextual_claims_verified':48,
       'use_sites_checked':51,'new_independent_negative_cases':dict(cases)},ensure_ascii=False,sort_keys=True,indent=2))
if __name__=='__main__':main()
