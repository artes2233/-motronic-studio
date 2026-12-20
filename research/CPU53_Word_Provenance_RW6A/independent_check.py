#!/usr/bin/env python3
"""Independent bytewise verification of CPU53 boot witness and archived word provenance."""
import sys,struct,csv,zipfile,hashlib,collections,io,json
from pathlib import Path
from audit_words import analyze,classify,parse,require,S,off
def crosscheck(blob, table):
    rows=list(csv.DictReader(table.open()));last={};change={};q=0;prev=None
    # independent streaming byte-by-byte algorithm, not analyze() op grouping.
    for i,r in enumerate(S.iter_unpack(blob)):
        t,s,pc,req,a,w,phase,irq,wr,old,val=r
        if wr:
            last[a]=(i,t,s,pc,phase)
            if old!=val:change[a]=last[a]
        elif w==2 and a%2==1:
            if prev is None or prev[0]!=i-1 or prev[1][4]!=a-1 or prev[1][8] or prev[1][5]!=2:raise ValueError('orphan')
            v=rows[q];q+=1;require(int(v['record'])==i-1 and int(v['raw16'])==prev[1][10]+256*val,'read word')
            l,h=last.get(a-1),last.get(a)
            # word event equivalence is adjacency AND width metadata, not same PC/step.
            rr=blob
            def same(l,h):
                if not l or not h or l[0]+1!=h[0]:return False
                u,z=S.unpack_from(rr,l[0]*24),S.unpack_from(rr,h[0]*24)
                return u[5]==z[5]==2 and u[:3]==z[:3] and u[5:9]==z[5:9]
            label='BOTH_UNKNOWN' if l is None and h is None else 'ONE_UNKNOWN' if l is None or h is None else 'SAME_WORD_STORE' if same(l,h) else 'DISTINCT_STORES_SAME_STEP' if l[1:]==h[1:] else 'DISTINCT_STORES'
            require(v['writer_class']==label,'independent class')
            for name,d in [('low_write',l),('high_write',h),('low_change',change.get(a-1)),('high_change',change.get(a))]:
                require(v[name+'_tick']==('' if d is None else str(d[1])) and v[name+'_step']==('' if d is None else str(d[2])) and v[name+'_pc']==('' if d is None else f'{d[3]:04X}'),'independent provenance '+name)
        prev=(i,r)
    require(q==len(rows),'read count')
    return q
def boot_check(p):
    b=(p/'watch/ram_access.bin').read_bytes();rr=list(S.iter_unpack(b));pairs=[];pending=None;reads=[]
    for i,r in enumerate(rr):
        if r[4]==0x6b and r[2]==0x2f79 and r[8]:
            require(pending is None,'overlapping pair');pending=(i,r);reads=[]
        elif r[4]==0x6a and r[2]==0x2f7d and r[8]:
            require(pending is not None,'orphan low store');j,u=pending
            require(u[5]==r[5]==1,'byte width')
            changed=u[9]!=u[10] or r[9]!=r[10]
            pairs.append([j,i,u[0],r[0],r[0]-u[0],r[1]-u[1],int(changed),len(reads),';'.join(f'{x[0]}:{x[2]:04X}:{x[4]:04X}:{x[10]:02X}' for x in reads)])
            pending=None
        elif pending and r[4] in (0x6a,0x6b) and not r[8]:reads.append(r)
    require(pending is None,'unfinished pair')
    with (p/'pairs.csv').open('x',newline='') as f:
        w=csv.writer(f);w.writerow(['high_record','low_record','high_tick','low_tick','delta_ticks','delta_steps','changed','read_byte_records_inside','inside_reads_tick_pc_address_raw']);w.writerows(pairs)
    return {'pairs':len(pairs),'changed_pairs':sum(x[6] for x in pairs),'interposed_read_pairs':sum(bool(x[7]) for x in pairs),'max_gap':max(x[4] for x in pairs),'nonadjacent_steps':sum(x[5]>1 for x in pairs)}
def synthetic():
    def rec(t,a,w,wr,old,val,pc=0x8000):return S.pack(t,t,pc,a,a,w,2,255,wr,old,val)
    start=bytearray(8424);end=bytearray(start);a=0x6a;end[off(a)]=1;end[off(a+1)]=2
    # unknown -> single known -> two separate same-step stores -> word store -> unchanged byte store
    b=b''.join([rec(1,a,2,0,0,0),rec(1,a+1,2,0,0,0),rec(2,a,1,1,0,1),
     rec(3,a,2,0,1,1),rec(3,a+1,2,0,0,0),rec(4,a,1,1,1,1),rec(4,a+1,1,1,0,2),
     rec(5,a,2,0,1,1),rec(5,a+1,2,0,2,2),rec(6,a,2,1,1,1),rec(6,a+1,2,1,2,2),
     rec(7,a,2,0,1,1),rec(7,a+1,2,0,2,2),rec(8,a,1,1,1,1),
     rec(9,a,2,0,1,1),rec(9,a+1,2,0,2,2)])
    meta=[{'records':'0','mirror_mask':'8191','tick':'0','step':'0'},{'records':str(len(b)//24),'mirror_mask':'8191','tick':'10','step':'10'}]
    _,rows,_,_,_=analyze(b,start,end,meta)
    require([r[7] for r in rows]==['BOTH_UNKNOWN','ONE_UNKNOWN','DISTINCT_STORES_SAME_STEP','SAME_WORD_STORE','DISTINCT_STORES'],'synthetic classification')
    require(rows[-1][9]==8 and rows[-1][19]==2,'unchanged write not change')
    return 'PASS: 5 classes and unchanged store age separated'
if __name__=='__main__':
    f,results,boot=map(Path,sys.argv[1:]);report={}
    with zipfile.ZipFile(f) as z:
        for run in ('base','adc'):report[run]=crosscheck(z.read(run+'/ram_access.bin'),results/(run+'_word_reads.csv'))
    report['boot']=crosscheck((boot/'watch/ram_access.bin').read_bytes(),boot/'word_reads.csv')
    report['boot_pair_check']=boot_check(boot)
    report['synthetic']=synthetic()
    print(json.dumps(report,indent=2))
