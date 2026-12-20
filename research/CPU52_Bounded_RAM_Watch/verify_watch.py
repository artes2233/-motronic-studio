#!/usr/bin/env python3
"""Strict independent projection and last-byte-writer query; no guest access."""
import argparse,csv,hashlib,json,struct,zipfile
from pathlib import Path
S=struct.Struct('<QIHHHBBBBBB')
NAMES={'trace.csv','exchange.csv','speed.csv','maps.csv','diagnostics.csv','engine_status.csv','adc_conversions.csv','bus_outputs.csv','summary.txt'}
EXTRA={'ram_access.bin','ram_window.csv','ram_start.bin','ram_end.bin'}
PIN='1d971720bf659e22de61bb221f80cec9e3cf728d0d856db169c481105f77e890'
def require(ok,msg):
    if not ok:raise ValueError(msg)
def sha(b):return hashlib.sha256(b).hexdigest()
def offset(a):
    if 0x18<=a<0x100:return a-0x18
    if 0x4000<=a<0x6000:return 0xe8+a-0x4000
    raise ValueError('RAM address')
def audit(p,blob_override=None,emit=None):
    p=Path(p)
    for f in p.iterdir():require(f.is_file() and f.stat().st_size<=4*1024*1024,'file cap')
    require(sum(f.stat().st_size for f in p.iterdir())<=32*1024*1024,'aggregate cap')
    require((p/'summary.txt').read_text().startswith('status=complete '),'incomplete run')
    with (p/'ram_window.csv').open() as f: meta=list(csv.DictReader(f,delimiter=';'))
    require(len(meta)==2 and [r['boundary'] for r in meta]==['start','end'],'window')
    lo,hi=meta;watch=lo['watch_hex'].split(',');sel={int(x,16) for x in watch}
    require(0<len(sel)<=64 and watch==[f'{a:04X}' for a in sorted(sel)] and lo['watch_hex']==hi['watch_hex'],'watch')
    for a in sel:offset(a)
    require(lo['mirror_mask']==hi['mirror_mask']=='8191' and int(lo['records'])==0,'profile')
    start=(p/'ram_start.bin').read_bytes();end=(p/'ram_end.bin').read_bytes();require(len(start)==len(end)==0x20e8,'snapshot size')
    blob=(p/'ram_access.bin').read_bytes() if blob_override is None else blob_override
    require(len(blob)%24==0 and len(blob)<=4*1024*1024 and len(blob)//24==int(hi['records']),'record size/count')
    mem=bytearray(start);last={};prev=(int(lo['tick']),int(lo['step']));links=[];records=list(S.iter_unpack(blob));writes=unknown=words=partial=0
    for i,r in enumerate(records):
        t,s,pc,req,a,w,phase,irq,wr,old,new=r
        require(a in sel and a==req and w in (1,2) and wr in (0,1) and phase in (1,2) and (irq<16 if phase==1 else irq==255),'record metadata')
        require(prev<=(t,s) and int(lo['step'])<=s<int(hi['step']) and int(lo['tick'])<=t<=int(hi['tick']),'record order/window');prev=(t,s)
        j=offset(a);require(mem[j]==old,'old RAW mismatch')
        if wr:mem[j]=new;last[a]=i;writes+=1
        else:
            require(old==new,'read value')
            k=last.get(a);src=records[k] if k is not None else None
            unknown+=src is None
            links.append([i,t,s,f'{pc:04X}',phase,f'{a:04X}',w,new,'' if src is None else k,'' if src is None else src[0],'' if src is None else f'{src[2]:04X}','UNKNOWN_BEFORE_WINDOW' if src is None else 'LAST_OBSERVED_BYTE_WRITE'])
    require(all(mem[offset(a)]==end[offset(a)] for a in sel),'selected end snapshot')
    i=0
    while i<len(records):
        r=records[i];a=r[4]
        if r[5]==2:
            if (a^1) not in sel:partial+=1
            else:
                require(a%2==0 and i+1<len(records),'unpaired word')
                q=records[i+1];require(q[:3]==r[:3] and q[3]==r[3]+1 and q[4]==a+1 and q[5:9]==r[5:9],'word pairing');words+=1;i+=1
        i+=1
    if emit:
        with Path(emit).open('x',newline='') as f:
            w=csv.writer(f);w.writerow(['record','tick','step','pc','phase','address','operation_width','raw_byte','writer_record','writer_tick','writer_pc','status']);w.writerows(links)
    return {'records':len(records),'writes':writes,'reads':len(links),'unknown_writer_reads':unknown,'full_word_operations':words,'partial_word_byte_records':partial,'selected_bytes':len(sel),'sha256':sha(blob)}
def verify(root,archive):
    require(sha(archive.read_bytes())==PIN,'CPU51 pin');result={}
    with zipfile.ZipFile(archive) as z:
        require(z.testzip() is None,'CRC')
        for run,ref in [('base','base'),('adc','adc'),('partial','adc'),('off','base')]:
            p=root/run;require({x.name for x in p.iterdir()}==NAMES|(EXTRA if run!='off' else set()),'output set')
            for n in NAMES:require((p/n).read_bytes()==z.read(f'{ref}/{n}'),'stock output '+n)
            if run=='off':result[run]={'stock_exact':9};continue
            info=audit(p,emit=root/(run+'_read_writers.csv'))
            with (p/'ram_window.csv').open() as f:meta=list(csv.DictReader(f,delimiter=';'))
            sel={int(x,16) for x in meta[0]['watch_hex'].split(',')}
            orig=z.read(f'{ref}/ram_access.bin');projection=b''.join(S.pack(*r) for r in S.iter_unpack(orig) if r[4] in sel)
            require(projection==(p/'ram_access.bin').read_bytes(),'projection mismatch')
            for n in ('ram_start.bin','ram_end.bin'):require((p/n).read_bytes()==z.read(f'{ref}/{n}'),'snapshot mismatch')
            for a,b in zip(meta,csv.DictReader(z.read(f'{ref}/ram_window.csv').decode().splitlines(),delimiter=';')):
                require(all(a[k]==b[k] for k in ('boundary','step','tick','pc','mirror_mask')),'boundary mismatch')
            info.update(stock_exact=9,projection_exact=True,full_snapshots_exact=2,original_records=len(orig)//24);result[run]=info
    p=root/'adc';blob=(p/'ram_access.bin').read_bytes()
    bad=bytearray(blob);bad[22]^=1
    for name,data in [('corrupt_old',bad),('truncated',blob[:-1]),('extra_record',blob+blob[:24])]:
        try:audit(p,data)
        except ValueError:result[name]='REJECTED'
        else:raise ValueError('negative accepted '+name)
    return result
if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('root',type=Path);p.add_argument('--reference',type=Path);p.add_argument('--query-csv',type=Path);a=p.parse_args()
    print(json.dumps(verify(a.root,a.reference) if a.reference else audit(a.root,emit=a.query_csv),indent=2))
