"""Run one logical RAM cell edit and rollback per map in an isolated Zero Cal emulator."""
from pathlib import Path
from concurrent.futures import ThreadPoolExecutor
from collections import Counter, defaultdict
import argparse
import json
import subprocess
import offline_matrix as q

ZERO='f0ddb26d396827a4e8e8911abcc824057a2149f74b69284499ce6bb1d63f88fb'
READY_STAMP=b'RAM_MAP_COPY 99 8191 20480 20734 20986 24270'
def parse(p,speeds):
    H=defaultdict(list);P={};S={}; X={}; pending=[]; off=False
    for row in p.stdout.splitlines():
        q.need(not off,'output after OFF')
        tag,*f=row.split()
        if tag==b'X':
            role=f[0].decode();slot,t,i,a,old,new=map(int,f[1:])
            q.need(role in ('B','A2') and role not in X,'duplicate intervention')
            X[role]=(slot,t,i,a,old,new)
        elif tag==b'H':
            i,n,t,pc,a,v=map(int,f);q.need(1<=i<=99 and 0x54fc<=a<0x5ece and 0<=v<=255,'H range')
            pending.append((i,n,t,pc,a,v))
        elif tag==b'P':
            i,st,en,j,a,n,pc,lo,hi=map(int,f)
            q.need(i not in P and i==len(S) and st<=en and n>0 and lo<=hi<=255,'P shape')
            P[i]=(st,en,j,a,n,pc,lo,hi)
        elif tag==b'S':
            slot,st,en,steps,rpm,count,*ram=map(int,f)
            q.need(slot==len(S)<len(speeds) and rpm==speeds[slot] and count==len(pending) and len(ram)==8 and
                   (slot==0 and st==0 or slot>0 and st==S[slot-1][1]) and
                   (slot+1)*480000<=en<(slot+1)*480000+256,'S timing')
            for i,n,t,pc,a,v in pending:
                q.need(st<=t<=en,'unjoined map read')
                H[i].append((slot,t,a,v,pc,n))
            if slot in P:q.need(st<=P[slot][0]<=P[slot][1]<=en,'unjoined target receipt')
            S[slot]=(st,en,rpm,tuple(ram));pending.clear()
        elif tag==b'OFF':
            n,t=map(int,f)
            q.need(n==len(speeds)==len(S) and t==S[n-1][1] and not pending,'terminal')
            off=True
        else: raise ValueError('unknown worker row: '+str(tag))
    return dict(H=H,P=P,S=S,X=X,clean=p.returncode==0 and off and p.stderr.strip()==READY_STAMP,
                exit=p.returncode,label=p.stderr.decode('ascii','replace').strip()[:200])

def ordered_targets(cat,base,first_slot=141):
    for i,a,end,w in cat:
        lo,hi=a-0x9a00,end-0x9a00
        by=defaultdict(list)
        for slot,t,addr,raw,pc,n in base['H'].get(i,[]):
            q.need(lo<=addr<hi,'map identity overlap')
            if first_slot<=slot<len(base['S'])-4:by[addr].append(slot)
        repetitions=Counter({k:len(v) for k,v in by.items()})
        addr=max(repetitions,key=lambda k:(repetitions[k],-k)) if repetitions else lo
        slots=by.get(addr,[])
        if slots:
            # A cluster offers a chance of native exposure without triggering a different input.
            best=max(slots,key=lambda s:(sum(s<=j<s+6 for j in slots),-s))
        else:best=184
        yield i,addr,best,min(best+6,len(base['S'])-2)

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--first',type=int,default=1);p.add_argument('--last',type=int,default=99)
    p.add_argument('--workers',type=int,default=2);p.add_argument('--skip-sham',action='store_true')
    p.add_argument('--ids',type=int,nargs='+',required=True)
    p.add_argument('--first-safe-slot',type=int,choices=(49,141),default=141)
    p.add_argument('worker',type=Path);p.add_argument('worker_sha')
    p.add_argument('assets',type=Path);p.add_argument('maps',type=Path)
    p.add_argument('tape',type=Path)
    args=p.parse_args()
    q.need(1<=args.first<=args.last<=99 and 1<=args.workers<=4,'trial scope')
    worker=args.worker.resolve(strict=True);assets=args.assets.resolve(strict=True)
    stock=q.raw(assets/'stock7951.bin',q.STOCK_SHA)
    z=q.raw(assets/'7951.bin',ZERO)
    q.need(z[0x6a00:0x799c]==stock[0x6a00:0x799c],'not calibration-identical')
    q.raw(assets/'mask.bin',q.MASK_SHA);q.raw(assets/'boot.csv',q.BOOT_SHA)
    q.raw(worker,args.worker_sha)
    tape=args.tape.read_bytes()
    speeds=[int(x.split()[1]) for x in tape.splitlines() if x.startswith(b'1 ')]
    tape_pins={'d12d3c0f477c0fd9a7a987bb5288ba538b4b598e78b8054ace395c8d5ae338a0':433,
               '4323c99f6a241ad3a2e75a60f927f4538c0e8f8641ac586949b12c9e5008dc02':326}
    q.need(tape_pins.get(q.h(tape))==len(speeds),'unexpected input tape')
    if args.first_safe_slot==49:q.need(len(speeds)==433,'early override only on original baseline tape')
    cat=q.get_catalog(args.maps,stock)
    def launch(*v):
        p=subprocess.run([str(worker),'boot.csv',*map(str,v)],cwd=assets,input=tape,capture_output=True,timeout=200)
        return parse(p,speeds)
    a=launch()
    q.need(a['clean'] and not a['X'] and not a['P'],'baseline not intact')
    print(json.dumps(dict(phase='BASELINE',maps=len(a['H']),windows=len(a['S']),firmware_sha=ZERO,
                          worker_sha=args.worker_sha,tape_sha=q.h(tape),identity=a['label'])),flush=True)
    def one(target):
        i,addr,start,end=target
        old=z[addr+0x1a00];new=old+1 if old<255 else 254
        if not args.skip_sham:
            sham=launch(i,addr,start,end,0)
            q.need(sham['clean'] and sham['S']==a['S'] and sham['H']==a['H'] and
                   sham['X']['B'][4:]==(old,old) and sham['X']['A2'][4:]==(old,old) and
                   all(v[-2:]==(old,old) for v in sham['P'].values()),'sham differs from passive observer')
        test=launch(i,addr,start,end,1)
        X,S,P=test['X'],test['S'],test['P']
        q.need(all(test['S'][j]==a['S'][j] for j in range(min(start,len(S)))),'prior state differs')
        applied=('B' in X and X['B']==(start,a['S'][start][0],i,addr,old,new))
        restored=('A2' in X and X['A2']==(end,S[end-1][1],i,addr,new,old))
        b=[j for j,v in P.items() if start<=j<end and v[2:4]==(i,addr) and v[-2:]==(new,new)]
        a1=[j for j,v in P.items() if j<start and v[2:4]==(i,addr) and v[-2:]==(old,old)]
        a2=[j for j,v in P.items() if j>=end and v[2:4]==(i,addr) and v[-2:]==(old,old)]
        differences=[j for j in S if start<=j<end and S[j][3]!=a['S'][j][3]]
        changed=None
        if b and test['clean']:
            either=next((j for j in differences if j>=min(b)),None)
            if either is not None:
                changed={'slot':either,'signals':[k for k,x,y in zip(('CD','D2','D4','AE','44D8','44D9','44E2','44E3'),
                    a['S'][either][3],S[either][3]) if x!=y]}
        after=list(range(end,min(end+6,len(S))))
        back=None if not test['clean'] or not b or not after else all(S[j][3]==a['S'][j][3] for j in after)
        return dict(id=i,ram=f'{addr:04X}',before=old,after=new,B_window=[start,end],patched_ram=applied,
            restored_ram=restored and test['clean'],map_windows_baseline=len(a['H'].get(i,[])),exact_byte_read_A1=len(a1),
            exact_byte_read_B=len(b),exact_byte_read_A2=len(a2),sampled_change_at_or_after_observation=changed,
            downstream_returns_in_first_six_windows=back,cross_check='same-tape-individual-sham' if not args.skip_sham else 'shared-passive-baseline',
            no_serial=True,rom_mask_unchanged_checks_pass=test['clean'],clean_off=test['clean'],exit=test['exit'],diagnostic=test['label'])
    with ThreadPoolExecutor(max_workers=args.workers) as pool:
        ids=set(args.ids)
        q.need(len(ids)==len(args.ids) and all(1<=i<=99 for i in ids),'duplicate/out-of-range requested map')
        for x in pool.map(one,[v for v in ordered_targets(cat,a,args.first_safe_slot) if v[0] in ids]):
            print(json.dumps(x),flush=True)
    q.raw(assets/'7951.bin',ZERO);q.raw(assets/'mask.bin',q.MASK_SHA);q.raw(worker,args.worker_sha)
if __name__=='__main__':main()
