"""Normal simulated inputs + pinned B25 worker + actual J1 receipt, no guest edits."""
from pathlib import Path
from hashlib import sha256
from time import monotonic_ns
from statistics import mean
from collections import Counter
from dataclasses import asdict
import json, re, subprocess, sys
from prospective_iac import assert_pins, fixture_view
from feedback import Feedback, Calibration, Intent, Inputs, need
from rotor_iac import Rotor
BOOT=[0]*48+[160]*30+[270]*60+[840]*150
B0,B1,END=50,200,950
LOADS=(1.5,3.0)
DIRS=(0,-1,1)
def ms(): return monotonic_ns()//1_000_000
def main(exe,assets,inc,workerh,mode='full'):
    need(mode in ('full','maf-holdout'),'unknown experiment')
    loops=(3.0,)
    directions=(0,1)
    freeze_maf=mode=='maf-holdout'
    exe,assets=Path(exe).resolve(),Path(assets).resolve()
    assert_pins(assets)
    need(sha256(exe.read_bytes()).hexdigest()==workerh,'exact worker')
    rom=(assets/'7951.bin').read_bytes()
    bodies=[tuple(int(x,16) for x in r) for r in re.findall(r'{0x([0-9A-F]{4}),0x([0-9A-F]{4})}',Path(inc).read_text())]
    need(len(bodies)==99,'exact map geometry')
    raw={}
    for nm in loops:
        for direction in directions:
            seen=[]; ref=[]; r=Rotor(); rows=[]; steps=0; count=Counter()
            def control(x):
                delta=(x.hso3_high_ticks-x.hso2_high_ticks)/x.span_ticks
                seen.append((x.ticket.slot,delta))
                return Intent(idle=(1+delta)/2)
            co=Feedback(f'{int(nm*100):04x}{direction+1:02x}'.ljust(32,'0'),pinned_worker=True,
                        calibration=Calibration('model differential duty, not measured valve',control))
            p=subprocess.Popen([str(exe),'stand_zero.boot.csv'],cwd=assets,text=True,bufsize=1,
                               stdin=subprocess.PIPE,stdout=subprocess.PIPE,stderr=subprocess.PIPE)
            waits=[]
            try:
                for i in range(len(BOOT)+END):
                    j=i-len(BOOT); load=nm if B0<=j<B1 else 0.
                    def step(intent):
                        if j<0:
                            return Inputs(BOOT[i]*1000,(126,100,811,360,728,240),0,0,20)
                        need(intent is not None and intent.idle is not None and seen[-1][0]==i-1,'missing delayed qualified J1 for exact previous model window')
                        # Exact same first B input in all arms, since a response
                        # to the disturbance can't be observed yet.
                        d=mean(ref) if j<=B0 else intent.idle*2-1
                        rpm,maf,*_ = r.step(d,mean(ref),direction,load)
                        return Inputs(round(rpm*1000),(126 if freeze_maf else maf,100,811,360,728,240),0,0,20)
                    # Offline simulation uses model windows, not GUI/wall freshness.
                    # Runtime application has not been changed.
                    actual_start=ms()
                    t=co.begin(i*40,step);p.stdin.write(t.inputs.wire()+'\n');p.stdin.flush()
                    v,steps,cd=fixture_view(t,p,rom,bodies,steps)
                    waits.append(ms()-actual_start)
                    o=co.accept(t,i*40+1,v);need(o is not None,'worker omitted the matching receipt')
                    diff=(o.hso3_high_ticks-o.hso2_high_ticks)/o.span_ticks
                    if -50<=j<0:ref.append(diff)
                    if j>=0:
                        rows.append(dict(slot=j,rpm=t.inputs.rpm_milli/1000,cd=40*cd,maf_adc=t.inputs.adc[0],
                            position=r.position,air_kg_h=r.air_kg_h,diff=diff,load_nm=load,
                            duty2=o.hso2_high_ticks/o.span_ticks,duty3=o.hso3_high_ticks/o.span_ticks,native_tick=o.end))
                    count['hsocam']+=o.hso0_timer_edges;count['fuel_accepted']+=o.fuel_acks
                p.stdin.write('0 0 0 0 0 0 0 0\n');p.stdin.flush()
                off=p.stdout.readline().strip()
                need(off==f'OFF {co.slot} {co.start}' and p.wait(timeout=10)==0 and not p.stderr.read() and not p.stdout.read(),'no clean OFF')
                raw[(nm,direction)]=(rows,mean(ref),dict(count),off,max(waits))
            except BaseException:
                p.kill();p.wait();raise
            finally:
                co.close()
    reports=[]
    for nm in loops:
        baseline=raw[(nm,0)][0]
        for direction in directions:
            rows,ref,count,off,wall_max=raw[(nm,direction)]
            need(rows[:B0+1]==baseline[:B0+1],'prehistory or first B differs')
            a1,B,a2=rows[:B0],rows[B0:B1],rows[B1:]
            q=lambda items,k: round(mean(x[k] for x in items),4)
            min_b=min(x['rpm'] for x in B)
            return_err=abs(q(a2[-25:],'rpm')-q(a1[-25:],'rpm'))
            rpm_span=max(x['rpm'] for x in a2[-25:])-min(x['rpm'] for x in a2[-25:])
            rep=dict(load_nm=nm,polarity=direction,reference_duty_difference=ref,off=off,native_counts=count,wall_max_ms_unqualified=wall_max,
              a2_peak_rpm=round(max(x['rpm'] for x in a2),3),
              a2_first_1s_within_25_sec=next((round(i*.04,2) for i in range(len(a2)-24)
                       if all(abs(v['rpm']-q(a1[-25:],'rpm'))<=25 for v in a2[i:i+25])),None),
              b_min=min_b,b_tail_rpm=q(B[-25:],'rpm'),a2_tail_rpm=q(a2[-25:],'rpm'),a2_error_rpm=round(return_err,3),
              a2_tail_span_rpm=round(rpm_span,3),a2_pass=return_err<=25 and rpm_span<=20,
              b_air_kg_h=q(B[-25:],'air_kg_h'),b_maf_raw=q(B[-25:],'maf_adc'),
              witness=[rows[i] for i in (49,50,51,52,75,199,200,201,349,499,699,949)])
            reports.append(rep)
    for rep in reports:
        ctl=next(x for x in reports if x['load_nm']==rep['load_nm'] and x['polarity']==0)
        rep['b_improvement_rpm']=round(rep['b_tail_rpm']-ctl['b_tail_rpm'],3)
    verdict=all(x['a2_pass'] and x['b_improvement_rpm']>=10 for x in reports if x['polarity']==1)
    assert_pins(assets)
    print(json.dumps(dict(profile='stock B25 virtual + uncalibrated two-winding model',
       native_oscillator_hz=12000000,b25_compat=True,worker_sha256=workerh,window_ms=40,
       time_scope='deterministic model windows; not desktop realtime or wall freshness',
       maf_feedback_to_guest=not freeze_maf,
       targets_or_holding_after_boot=False,hypothetical_inertia_kgm2=.20,closed_loop_acceptance=verdict,results=reports),indent=2))
if __name__=='__main__':main(*sys.argv[1:])
