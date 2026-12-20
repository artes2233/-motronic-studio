#!/usr/bin/env python3
"""Compare CPU44 paired instruction streams. Requires numpy and pandas."""
import csv, hashlib, pathlib, collections
import numpy as np
import pandas as pd
root=pathlib.Path(__file__).resolve().parent
stats=[]; sites=collections.defaultdict(collections.Counter); differences=collections.Counter(); outside=collections.Counter(); irq=collections.Counter()
def sha(p):
    h=hashlib.sha256()
    with p.open('rb') as f:
        for block in iter(lambda:f.read(1048576),b''): h.update(block)
    return h.hexdigest()
with (root/'flag_deltas.csv').open('w') as delta, (root/'full_stream_hashes.csv').open('w') as hashes:
    dw=csv.writer(delta); hw=csv.writer(hashes)
    dw.writerow(['rom','mode','step','actual_pc','pc_after','base_psw','candidate_psw','sp','pending','inside_window'])
    hw.writerow(['path','bytes','sha256'])
    for r in ['b20','b25','cfaf']:
        for m in [0,1]:
            a0=root/f'{r}_{m}_base'; b0=root/f'{r}_{m}_n_only'
            a=np.memmap(a0/'full_flags.bin',dtype='<u2',mode='r').reshape(-1,5)
            b=np.memmap(b0/'full_flags.bin',dtype='<u2',mode='r').reshape(-1,5)
            assert a.shape==b.shape
            mask=a[:,2]^b[:,2]
            assert np.all((mask==0)|(mask==0x4000))
            assert np.array_equal(a[:,[0,1,3,4]],b[:,[0,1,3,4]])
            ix=np.flatnonzero(mask)
            window=pd.read_csv(a0/'norml_liveness.csv')
            window['site']=window.actual_pc.where(window.offset==0).ffill()
            known=set(window.step)
            out=[i for i in ix if i not in known]
            outside.update(int(a[i,0]) for i in out)
            differences.update(map(int,a[ix,0]))
            for i in ix:
                dw.writerow([r,m,i,*[f'{int(v):04X}' for v in [a[i,0],a[i,1],a[i,2],b[i,2],a[i,3],a[i,4]]],int(i in known)])
            for site,g in window.groupby('site'):
                for ev,gg in g.groupby('event'):
                    ds=[int(x) for x in gg.step if mask[x]]
                    t=sites[site]; t['events']+=1; t['changed']+=bool(ds)
                    t['offset0']+=bool(mask[gg.step.iloc[0]])
                    t['offset1']+=len(gg)>1 and bool(mask[gg.step.iloc[1]])
                    if len(gg)>1 and gg.actual_pc.iloc[1] in ['800c','8014','8008']:
                        irq[gg.actual_pc.iloc[1]]+=1; t['irq_after']+=1
                    if ds: t['max_offset']=max(t['max_offset'],max(ds)-int(gg.step.iloc[0]))
            files=[f for f in a0.iterdir() if f.is_file() and f.name not in ('full_flags.bin','norml_liveness.csv')]
            unequal=[f.name for f in files if sha(f)!=sha(b0/f.name)]
            assert not unequal,unequal
            stats.append([r,m,len(a),len(ix),len(out),len(unequal)])
            for f in [a0/'full_flags.bin',b0/'full_flags.bin']:
                hw.writerow([str(f.relative_to(root)),f.stat().st_size,sha(f)])
with (root/'pair_summary.csv').open('w') as f:
    cw=csv.writer(f);cw.writerow(['rom','mode','paired_steps','N_only_diff_steps','diff_outside_window','ordinary_file_differences']);cw.writerows(stats)
with (root/'site_summary.csv').open('w') as f:
    cw=csv.writer(f);keys=['events','changed','offset0','offset1','irq_after','max_offset'];cw.writerow(['pc',*keys])
    for site,t in sorted(sites.items()):cw.writerow([site,*[t[k] for k in keys]])
with (root/'delta_pc_summary.csv').open('w') as f:
    cw=csv.writer(f);cw.writerow(['pc','N_only_diff_steps','outside_window'])
    for pc,n in sorted(differences.items()):cw.writerow([f'{pc:04X}',n,outside[pc]])
print('PASS: paired steps',sum(x[2] for x in stats),'N-only difference steps',sum(x[3] for x in stats),'outside window',sum(x[4] for x in stats),'IRQ immediately after NORML',sum(irq.values()))
