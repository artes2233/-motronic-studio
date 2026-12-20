#!/usr/bin/env python3
"""Generate and run bounded warm-idle candidate(s) on original 405 B25 VM."""
import argparse,csv,hashlib,json,subprocess,sys
from pathlib import Path
from collections import Counter
from decimal import Decimal
from fractions import Fraction
from run405 import PINS,SCHEMA,digest,render,validate
PROFILE='motronic405-warm-bench-v1'
BASE=[190,222,80,800,555,666,400,888]
MUX=[715,206,864,876,888,900,912,924]
HORIZON=48000000
def plan(kind):
    raw=BASE[:]
    if kind=='flow700':raw[0]=244
    c=validate(dict(schema=SCHEMA,rpm_nominal=700,adc_raw10=raw,phase_enabled=True,
                    duration_model_cycles=HORIZON,steps=[]))
    init=[(0,'BOARD',0,32),(0,'P23',0,1)]
    init.extend((0,'ADC',k,v) for k,v in enumerate(raw))
    init.extend((0,'MUX',k,v) for k,v in enumerate(MUX))
    meta={}
    if kind in ('warm700','flow700'):
        if kind=='warm700':meta['goal']='candidate warm idle; no exact real electrical model'
        else:meta['goal']='single-input ADC0 comparison; no change to stock guards'
        q=[line for line in render(c).splitlines() if not line.startswith('0;')]
        tape=''.join(';'.join(map(str,e))+'\n' for e in init)+''.join(r+'\n' for r in q)
    else:
        seq=[500,650,800,900,1000,1000,950,900,850,800,750] if kind=='runup700' else []
        rows=init[:];origin=Fraction(120000);g=0
        def integer(t):return (2*t.numerator+t.denominator)//(2*t.denominator)
        while origin<HORIZON:
            speed=seq[g] if g<len(seq) else 700
            h=Fraction(4_000_000,speed)
            for k in range(1,117):
                t=integer(origin+k*h)
                if t<HORIZON:rows.append((t,'HSI',1,k%2))
            if g%2:
                t=integer(origin+3*h)
                width=integer(Fraction(5000,1500)*h) if kind=='angle700' else 5000
                if t<HORIZON:rows.append((t,'P23',0,0))
                if t+width<HORIZON:rows.append((t+width,'P23',0,1))
            origin+=120*h;g+=1
        order={'BOARD':0,'ADC':1,'MUX':2,'HSI':3,'P23':4}
        rows.sort(key=lambda r:(r[0],order[r[1]],r[2]))
        tape=''.join(';'.join(map(str,e))+'\n' for e in rows)
        meta['goal']='alternate synthetic P23 width preserving prior angular proportion' if kind=='angle700' else 'phased continuous synthetic crank run-up, then 700'
        meta['runup_nominal_rev_speeds']=seq
    meta.update(schema=PROFILE,fixture=kind,config=c,mux_raw10=MUX,
                labels={'mux0':'IAT model input / authored display bin 22','mux1':'ECT model input / authored display bin 90',
                        'adc0':'raw MAF input; authored voltage per DIOLUM, no kg/h',
                        'adc2':'raw TPS input; authored voltage per DIOLUM, no plate angle',
                        'adc3':'raw battery input; authored voltage per DIOLUM, no hardware voltage'},
                display_authored_only={'MAF_V':str(Decimal('1.899')+raw[0]*Decimal('0.003175')),
                    'TPS_V':str(raw[2]*Decimal('0.005')),'UBATT_V':str(raw[3]*Decimal('0.017025')),'IAT_T_NTC_bin':22,'ECT_T_NTC_bin':90},
                duration_model_cycles=HORIZON,motor_rpm_output='W4472 and CD digital codes of VM; no measured mechanical RPM',
                timebase='conditioned digital HSI1 and P23 under accepted VM /16 normalization; not a measured oscillator',
                no_physical_engine_or_ecu=True)
    return tape,meta
def readrows(p,f):
    with (p/f).open() as x:return list(csv.DictReader(x,delimiter=';'))
def run(a):
    if digest(a.rom)!=PINS['rom'] or digest(a.mask)!=PINS['mask']:raise ValueError('stock profile SHA mismatch')
    tape,meta=plan(a.kind)
    a.out.mkdir()
    events=a.out/'scenario.csv';events.write_text(tape)
    argv=[str(a.worker.resolve()),str(a.rom.resolve()),str(a.mask.resolve()),str(events.resolve()),str(a.out.resolve()),str(HORIZON)]
    request=f'STATUS 1\nRUN 2 12000000\nRUN 3 {HORIZON}\nFINISH 4\n'
    (a.out/'requests.log').write_text(request)
    with (a.out/'receipts.jsonl').open('w') as o,(a.out/'worker.log').open('w') as e:
        r=subprocess.run(argv,input=request,text=True,stdout=o,stderr=e,timeout=90)
    meta.update(worker_sha256=digest(a.worker),scenario_sha256=digest(events),
        rom_sha256=digest(a.rom),mask_sha256=digest(a.mask),native_exit_code=r.returncode)
    rec=[json.loads(s) for s in (a.out/'receipts.jsonl').read_text().splitlines()]
    meta['receipt_statuses']=[x['status'] for x in rec]
    p=a.out/'summary.txt'
    summary=p.read_text().strip() if p.exists() else None;meta['summary']=summary
    health=bool(r.returncode==0 and rec[-1]['status']=='SEALED_STOCK' and summary and 'ROM_check=PASS' in summary)
    meta['status']='complete' if health else 'incomplete'
    if health:
        tr=readrows(a.out,'trace.csv');q=[x for x in tr if int(x['cycles'])>=36_000_000]
        if not q:raise RuntimeError('missing bounded stable window')
        def hist(k):return dict(Counter(x[k] for x in q))
        meta['steady_window_model_cycles']=[36000000,HORIZON]
        meta['tail_histograms']={k:hist(k) for k in ('4472','CD','D0','D4','B6','B7','A8','A9','4006','400E','400F','457C','R8C','44D8','463C','463D','46D0','46D1')}
        meta['stable_idle_bit_B6_1']=all(int(x['B6'])&2 for x in q)
        meta['no_maf_fallback_4006_2_tail']=all(not(int(x['4006'])&4) for x in q)
        meta['native_phase_bit_A8_6_tail_enabled']=sum(bool(int(x['A8'])&64) for x in q)
        meta['tail_samples']=len(q)
    (a.out/'warm_run.json').write_text(json.dumps(meta,indent=2)+'\n')
    print(a.kind,summary or 'incomplete','stableB6.1=',meta.get('stable_idle_bit_B6_1'),'noMAFfall=',meta.get('no_maf_fallback_4006_2_tail'))
    return r.returncode if r.returncode else int(not health)
def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('kind',choices=('warm700','flow700','runup700','angle700'))
    for k in ('worker','rom','mask','out'):p.add_argument('--'+k,type=Path,required=True)
    raise SystemExit(run(p.parse_args()))
if __name__=='__main__':main()
