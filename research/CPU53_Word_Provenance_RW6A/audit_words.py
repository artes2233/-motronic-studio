#!/usr/bin/env python3
"""CPU53: offline word provenance; no VM or guest commands. Python 3 stdlib."""
import argparse, csv, hashlib, io, json, struct, zipfile
from pathlib import Path
from collections import Counter
S=struct.Struct('<QIHHHBBBBBB')
PINS={'full':'1d971720bf659e22de61bb221f80cec9e3cf728d0d856db169c481105f77e890','watch':'2472fb770dc42c0eac3347762e20e0c17a2dbd1a9ada6132261c4b8a36434148'}
def require(v,msg):
    if not v: raise ValueError(msg)
def sha(b):return hashlib.sha256(b).hexdigest()
def off(a):
    if 0x18<=a<0x100:return a-0x18
    if 0x4000<=a<0x6000:return a-0x4000+0xe8
    raise ValueError('address out of range')
def parse(blob,selection=None):
    require(len(blob)%24==0,'truncation')
    r=list(S.iter_unpack(blob));ops=[];i=0;prev=(-1,-1)
    while i<len(r):
        t,s,pc,req,a,w,ph,irq,wr,old,val=r[i]
        require((t,s)>=prev and (ph==1 and irq<16 or ph==2 and irq==255) and w in (1,2) and wr in (0,1) and req==a,'metadata/order')
        off(a);require(selection is None or a in selection,'unselected byte');prev=t,s
        n=1
        if w==2 and (selection is None or a^1 in selection):
            require(a%2==0 and i+1<len(r),'unpaired word')
            q=r[i+1];require(q[:3]==r[i][:3] and q[3:5]==(req+1,a+1) and q[5:9]==r[i][5:9],'invalid word pair');off(a+1);n=2
        ops.append((i,tuple(r[i:i+n])));i+=n
    return ops

def classify(lo,hi):
    if lo is None and hi is None:return 'BOTH_UNKNOWN'
    if lo is None or hi is None:return 'ONE_UNKNOWN'
    if lo[0]==hi[0]:return 'SAME_WORD_STORE'
    if lo[1][:3]==hi[1][:3] and lo[1][6:8]==hi[1][6:8]:return 'DISTINCT_STORES_SAME_STEP'
    return 'DISTINCT_STORES'

def analyze(blob,start,end,meta,selection=None):
    require(len(start)==len(end)==8424,'snapshot size')
    lo,hi=meta; require(int(lo['records'])==0 and int(hi['records'])==len(blob)//24 and lo['mirror_mask']==hi['mirror_mask']=='8191','boundary metadata')
    mem=bytearray(start);last={};change={};stats=Counter();rows=[];target_writes=[];opmap={};counts=Counter()
    for idx,rs in parse(blob,selection):
        r=rs[0];t,s,pc,req,a,w,ph,irq,wr,old,val=r
        require(int(lo['tick'])<=t<=int(hi['tick']) and int(lo['step'])<=s<int(hi['step']),'outside window')
        for j,b in enumerate(rs):
            require(mem[off(b[4])]==b[9],'old RAW mismatch')
            if not wr:require(b[9]==b[10],'read RAW mismatch')
        stats['byte_records']+=len(rs); stats['operations']+=1
        if w==2 and len(rs)==1:stats['partial_word_operations']+=1
        if wr:
            for j,b in enumerate(rs):
                addr=b[4];last[addr]=(idx,b);mem[off(addr)]=b[10]
                if b[9]!=b[10]:change[addr]=(idx,b)
            if any(b[4] in (0x6a,0x6b,0x8c,0x8d,0x4472,0x4473,0x44d8,0x44d9,0x457c,0x457d) for b in rs):
                target_writes.append([idx,t,s,f'{pc:04X}',f'{a:04X}',w,len(rs),sum(b[9]<<(8*j) for j,b in enumerate(rs)),sum(b[10]<<(8*j) for j,b in enumerate(rs)),int(any(b[9]!=b[10] for b in rs))])
            continue
        if w!=2 or len(rs)!=2:continue
        stats['word_reads']+=1; l,h=last.get(a),last.get(a+1);lc,hc=change.get(a),change.get(a+1); label=classify(l,h); stats[label]+=1; counts[(a,label)]+=1
        # A logical word is coherent only if both byte writers were the SAME actual paired operation.
        # Same PC/step alone does not identify an operation; same RAW is not a timestamp.
        for z in (l,h,lc,hc):
            if z is not None:require(z[0]<idx,'nonpreceding writer')
        def fields(z):return ['', '', '', '', ''] if z is None else [z[0],z[1][0],z[1][1],f'{z[1][2]:04X}',z[1][6]]
        rows.append([idx,t,s,f'{pc:04X}',ph,f'{a:04X}',val+256*rs[1][10],label,*fields(l),*fields(h),*fields(lc),*fields(hc)])
        opmap[idx]=(rs,label,l,h)
    require(all(mem[off(a)]==end[off(a)] for a in selection) if selection is not None else mem==end,'end snapshot')
    return stats,rows,target_writes,counts,opmap

HDR=['record','tick','step','reader_pc','phase','address','raw16','writer_class']+[f'{p}_{k}' for p in ('low_write','high_write','low_change','high_change') for k in ('record','tick','step','pc','phase')]
WHDR=['record','tick','step','pc','address','width','observed_bytes','old_raw','new_raw','changed']
def write(path,header,rows):
    with path.open('x',newline='') as f:w=csv.writer(f);w.writerow(header);w.writerows(rows)
def load(z,run):
    p=run+'/';b=z.read(p+'ram_access.bin');s=z.read(p+'ram_start.bin');e=z.read(p+'ram_end.bin');m=list(csv.DictReader(io.StringIO(z.read(p+'ram_window.csv').decode()),delimiter=';'));require(len(m)==2 and [x['boundary'] for x in m]==['start','end'],'boundaries')
    return b,s,e,m

def main():
    p=argparse.ArgumentParser();p.add_argument('full',type=Path);p.add_argument('watch',type=Path);p.add_argument('out',type=Path);a=p.parse_args();a.out.mkdir(exist_ok=False);report={};witness=[];index=[]
    for k in PINS:require(sha(getattr(a,k).read_bytes())==PINS[k],k+' archive SHA')
    with zipfile.ZipFile(a.full) as f,zipfile.ZipFile(a.watch) as w:
        for z in (f,w):require(z.testzip() is None,'ZIP CRC')
        full={}
        for run in ('base','adc'):
            inp=load(f,run);res=analyze(*inp);full[run]=(inp,res);st,rows,wr,counts,ops=res;report['full_'+run]=dict(st)
            write(a.out/(run+'_word_reads.csv'),HDR,rows);write(a.out/(run+'_target_writes.csv'),WHDR,wr)
            write(a.out/(run+'_classes.csv'),['address','writer_class','count'],[[f'{ad:04X}',c,n] for (ad,c),n in sorted(counts.items())])
            for row in rows:
                if row[5] in ('006A','008C','4472','44D8','457C') or (row[7] in ('DISTINCT_STORES','DISTINCT_STORES_SAME_STEP') and len([x for x in witness if x[0]==run and x[8]==row[7]])<5):witness.append([run,*row])
        for run,ref in [('base','base'),('adc','adc'),('partial','adc')]:
            inp=load(w,run);sel={int(x,16) for x in inp[3][0]['watch_hex'].split(',')};st,rows,wr,counts,ops=analyze(*inp,selection=sel);report['watch_'+run]=dict(st)
            # Independent row-index map: filtered position -> full record position.
            rr=list(S.iter_unpack(full[ref][0][0]));ix=[i for i,r in enumerate(rr) if r[4] in sel];require(b''.join(S.pack(*rr[i]) for i in ix)==inp[0],'projection');require(inp[1:3]==full[ref][0][1:3],'snapshots')
            orig=full[ref][1][4]
            for i,(rs,cl,l,h) in ops.items():
                fr,fc,fl,fh=orig[ix[i]];require(rs==fr and cl==fc,'word class differs')
                require(all((x is None and y is None) or (x is not None and y is not None and ix[x[0]]==y[0] and x[1]==y[1]) for x,y in ((l,fl),(h,fh))),'word origin differs')
            report['watch_'+run]['full_word_links_exact']=len(ops)
        for label,z in [('full',f),('watch',w)]:
            for run in (('base','adc') if label=='full' else ('base','adc','partial')):
                for n in ('ram_access.bin','ram_start.bin','ram_end.bin','ram_window.csv'):
                    path=run+'/'+n;index.append([label,PINS[label],path,sha(z.read(path))])
        # Real trace negative mutations: malformed pair and old RAW; no guest writes.
        b,s,e,m=full['base'][0];rr=list(S.iter_unpack(b));k=next(i for i,r in enumerate(rr) if r[5]==2 and r[4]%2==0)
        for name,pos in [('bad_pair',24*(k+1)+16),('bad_old',22)]:
            q=bytearray(b);q[pos]^=1
            try:analyze(q,s,e,m)
            except ValueError as ex:report[name]='REJECTED: '+str(ex)
            else:raise ValueError('mutation accepted '+name)
    write(a.out/'witness.csv',['run',*HDR],witness);write(a.out/'sources.csv',['archive','archive_sha256','member','member_sha256'],index)
    (a.out/'result.json').write_text(json.dumps(report,indent=2,sort_keys=True)+'\n');print(json.dumps(report,indent=2,sort_keys=True))
if __name__=='__main__':main()
