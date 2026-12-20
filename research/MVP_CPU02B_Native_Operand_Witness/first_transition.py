#!/usr/bin/env python3
"""Find the first distinct read in the within-run 4490 sequence; no time alignment claim."""
import csv,json,sys,hashlib
from pathlib import Path
from verify import rows,access,get,need,num
p=Path(sys.argv[1]); dest=Path(sys.argv[2]); data={}
for run in ('base','aba'):
    r=rows(p/run/'operand_prefix.csv'); data[run]=r
seq={run:[x for x in rr if x['pc']=='e2ed'] for run,rr in data.items()}
i=next(i for i,(x,y) in enumerate(zip(seq['base'],seq['aba'])) if get(x,'R',2,0x4490)!=get(y,'R',2,0x4490))
need(i==147,'first divergent read ordinal')
result={'schema':'motronic.cpu.4490-transition/v1','comparison':'ordinal within separate runs, not synchronous event','first_distinct_read_ordinal':i+1,'runs':{}}
for run,rr in data.items():
    start=seq[run][i-1];end=seq[run][i];g=[r for r in rr if num(start,'step')<=num(r,'step')<num(end,'step')];w=[r for r in g if r['pc']=='e379'];need(len(w)==1,'store witness');w=w[0]; cc=next(r for r in g if r['pc']=='e30b');
    v=get(w,'W',2,0x4490);need(get(end,'R',2,0x4490)==v,'store then read')
    result['runs'][run]={'prefix_sha256':hashlib.sha256((p/run/'operand_prefix.csv').read_bytes()).hexdigest(),'prior_read_tick':num(start,'exec_tick'),'prior_4490':get(start,'R',2,0x4490),'cc_read_tick':num(cc,'exec_tick'),'cc_raw':get(cc,'R',1,0xcc),'store_tick':num(w,'exec_tick'),'stored4490':v,'next_read_tick':num(end,'exec_tick'),'next4490':get(end,'R',2,0x4490),'witness':g}
need(result['runs']['base']['cc_raw']==0 and result['runs']['aba']['cc_raw']==30,'CC contrast')
need(result['runs']['base']['stored4490']==0x0c20 and result['runs']['aba']['stored4490']==0x8c3b,'first contrast')
g=result['runs']['aba']['witness']; by={r['pc']:r for r in g}; need(get(by['e31e'],'R',1,0xee6a)==255 and get(by['e323'],'R',1,0x4660)==30 and get(by['e328'],'W',2,0x38)==255*30*2==0x3bc4,'candidate calculation'); need(get(by['e336'],'W',1,0x3a)==0x3b and get(by['e33c'],'R',1,0xea73)==12 and get(by['e341'],'W',1,0x3b)==0x8c,'candidate commit');
result['limit']='CC causal upstream and physical meaning not established by this witness.'
dest.write_text(json.dumps(result,indent=2)+'\n');print('first 4490 divergence: PASS')
