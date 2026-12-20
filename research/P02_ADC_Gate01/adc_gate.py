#!/usr/bin/env python3
"""Read-only batch ADC tape/trace consistency, source-specific (mux_enabled=false).
Does not execute or generate tapes. A PASS is not an authenticity/completeness proof.
"""
import argparse,bisect,csv,hashlib,io,json,re,sys
from pathlib import Path
MAX=16*1024*1024
HEADER=['cycle','pc','command','selector','raw10']

def need(ok,msg):
    if not ok: raise ValueError(msg)
def sha(b): return hashlib.sha256(b).hexdigest()
def read(p):
    with p.open('rb') as f: b=f.read(MAX+1)
    need(len(b)<=MAX,'input too large'); return b

def num(s,lo,hi):
    need(re.fullmatch(r'-?[0-9]+',s) is not None,'bad integer '+str(s))
    n=int(s);need(lo<=n<=hi,'integer range '+s);return n

def tape(b):
    ev=[[] for _ in range(8)];prev=-1;count=0
    for i,line in enumerate(b.decode('utf-8-sig').splitlines(),1):
        v=line.split('#',1)[0].replace(';',' ').split()
        if not v:continue
        need(len(v)==4,f'tape line {i}');t=num(v[0],0,4000000000);need(t>=prev,'unordered tape');prev=t
        k=v[1];a=num(v[2],0,65535);x=num(v[3],0,65535);count+=1
        need((k=='ADC' and a<8 and x<1024) or (k=='BOARD' and a==0 and t==0 and x<=60000) or (k=='P23' and a==0 and x<=1) or (k=='HSI' and a==1 and x<=1),'not a batch input')
        if k=='ADC':ev[a].append((t,x,i))
    need(all(e and e[0][0]==0 for e in ev),'explicit initial values required for all 8 channels')
    return ev,count

def audit(tape_bytes,adc_bytes,run_id):
    ev,n=tape(tape_bytes);times=[[v[0] for v in e] for e in ev];
    receipts=[dict(channel=c,tick=t,requested_raw=v,tape_line=l,samples=0,first_sample=None,last_sample=None,status='UNOBSERVED') for c,e in enumerate(ev) for t,v,l in e]
    index={r['tape_line']:r for r in receipts};counts=[0]*8;wrong_selector=0;ties=0;prev=-1;rows=0;bound=[];errors=[]
    reader=csv.reader(io.StringIO(adc_bytes.decode('ascii'),newline=''),delimiter=';')
    need(next(reader,None)==HEADER,'bad ADC header')
    for line,r in enumerate(reader,2):
        need(len(r)==5,f'ADC line {line}');t=num(r[0],0,4000000000);need(t>=prev,'unordered ADC trace');prev=t
        need(re.fullmatch(r'[0-9a-fA-F]{1,4}',r[1]) is not None,'bad PC');pc=int(r[1],16)
        cmd=num(r[2],0,255);sel=num(r[3],-1,7);raw=num(r[4],0,1023);c=cmd&7;rows+=1;counts[c]+=1
        if sel>=0 and sel!=c:wrong_selector+=1
        l=bisect.bisect_left(times[c],t);h=bisect.bisect_right(times[c],t)
        need(h>0,'no configured value')
        if l!=h and t!=0:
            # source feed and observer ordering at same tick is not recorded by this format.
            allowed={ev[c][h-1][1]}
            if l: allowed.add(ev[c][l-1][1])
            if raw not in allowed: errors.append({'line':line,'tick':t,'channel':c,'raw':raw,'allowed':sorted(allowed)})
            ties+=1;bound.append({'line':line,'tick':t,'channel':c,'raw':raw,'allowed':sorted(allowed)});continue
        _,v,source=ev[c][h-1]
        if raw!=v:
            errors.append({'line':line,'tick':t,'channel':c,'raw':raw,'expected':v,'tape_line':source});continue
        a=index[source];a['samples']+=1
        witness={'line':line,'tick':t,'pc':f'{pc:04X}','raw':raw,'command':cmd,'selector':sel}
        if a['first_sample'] is None:a['first_sample']=witness
        a['last_sample']=witness;a['status']='OBSERVED_CONSISTENT'
    need(rows>0,'empty ADC trace')
    for a in receipts:
        if a['first_sample'] is not None:a['first_sample_delay']=a['first_sample']['tick']-a['tick']
    return {'schema':'p02-adc-batch-gate-v1','run_id':run_id,'mode':'source bench.cpp mux_enabled=false','scenario_sha256':sha(tape_bytes),'adc_sha256':sha(adc_bytes),'tape_rows':n,'adc_rows':rows,'counts_by_command_low3':counts,'selector_differs_from_channel':wrong_selector,'boundary_unattributed_rows':ties,'boundary_rows':bound,'errors':errors,'receipts':receipts,'status':'FAIL' if errors else 'CONSISTENT','limitations':['no completeness or authenticity proof','no exact event application tick','no RAM publication or guest consumption evidence','not a physical ADC or time measurement']}

def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('scenario',type=Path);p.add_argument('adc',type=Path);p.add_argument('--run-id',required=True);p.add_argument('--out',type=Path,required=True);a=p.parse_args()
    try:
        result=audit(read(a.scenario),read(a.adc),a.run_id)
        with a.out.open('x',encoding='utf-8') as f:json.dump(result,f,indent=2);f.write('\n')
        print(result['status'],result['adc_rows'],len(result['errors']));return int(result['status']=='FAIL')
    except (ValueError,UnicodeError,OSError) as e:print('REJECT:',e,file=sys.stderr);return 2
if __name__=='__main__':sys.exit(main())
