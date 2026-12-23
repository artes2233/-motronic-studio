"""Live offline SIL using the stock B25 worker, simulated IAC only."""
from collections import Counter
from hashlib import sha256
import argparse
import json
import re
from pathlib import Path
import subprocess
from time import monotonic_ns
from feedback import Feedback, Inputs, Calibration, Intent, need

PINS={
 '7951.bin':'57302f5be00760fae50a1a4e033a19ba7206b0709201f44d5e21f086f4536822',
 'mask.bin':'5923ed1baf97bf52dcd9b01f62e9414239412af846ad310ae63c539a473e61b8',
 'normal_dme31.json':'fdfaf316ae5ef8a31e0e59ce77fb63403aed41e9385a45f83698edb91124cf60',
 'stand_zero.boot.csv':'416c503e269afee9b76a0995add82b8be6dce378fbaf6ba2fc8c5375ad69eb83',
}
SCRIPT=[0]*48+[160]*30+[270]*60+[840]*150
TRIAL=300
LOAD_BEGIN,LOAD_END=50,200
CONTROLS=dict(adc=(126,100,811,360,728,240),pedal=0,load=11,intake=20)

def assert_pins(assets):
    for f,want in PINS.items():
        need(sha256((assets/f).read_bytes()).hexdigest()==want,'input pin '+f)

def fixture_view(ticket,p,stock,ranges,previous_steps):
    rows={}
    hits={}
    for _ in range(103):
        line=p.stdout.readline()
        need(line and len(line)<1024,'truncated or oversized worker response')
        tag,*nums=line.rstrip('\r\n').split(' ')
        z=list(map(int,nums))
        if tag=='H':
            need(len(z)==6,'bad H width')
            ident,count,tick,pc,addr,raw=z
            need(1<=ident<=99 and ident not in hits and 1<=count<=360000
                 and 0<=pc<=65535 and ranges[ident-1][0]<=addr<ranges[ident-1][1]
                 and stock[addr-32768]==raw,'changed map event')
            hits[ident]=tick
        elif tag in ('J1','J2'):
            need(tag not in rows,'duplicate worker receipt')
            rows[tag]=z
        elif tag=='S':
            need(len(z)==14,'bad S width')
            slot,start,end,steps,rpm,count,*ram=z
            need((slot,start,rpm)==(ticket.slot,ticket.start,ticket.inputs.rpm_milli)
                 and count==len(hits) and steps>previous_steps and all(0<=v<=255 for v in ram)
                 and all(start<=t<end for t in hits.values()),'bad S or map window')
            need(rows.keys()=={'J1','J2'},'missing J receipt')
            aa,bb=rows['J1'],rows['J2']
            need(len(aa)==17 and len(bb)==20 and aa[:3]==bb[:3]==[slot,start,end],'bad J stamp')
            a2=dict(zip(('initial','final','highTicks','camRise','camFall','directRise','directFall'),aa[3:10]))
            a3=dict(zip(a2,aa[10:17]))
            ack,obs,due,latch,*bytes_=bb[3:12]
            need(len(bytes_)==5 and all(0<=b<=255 for b in bytes_)
                 and (0<=latch and latch+32==due<=obs if ack else not any(bb[4:12])),'bad J2 ACK')
            rise,fall=bb[15:17]
            raw=bytes_[3]+256*bytes_[4] if ack else None
            scope=dict(run=ticket.run,slot=slot,nativeStart=start,nativeEnd=end,nativeHz=12000000)
            return dict(run=ticket.run,source='B25_VM',done=False,nativeClockHz=12000000,timingProfile='B25_VM_COMPAT_12MHZ',
                frame=dict(slot=slot,nativeTick=end,rpm=rpm/1000,pedal=ticket.inputs.pedal,
                           load=ticket.inputs.load,air=ticket.inputs.intake),
                mapEvidence=dict(scope,schema='studio-v2-map-evidence/v1',kind='window',epoch=1,
                                 semantics='last-read-per-map-per-slot'),
                iacEvidence=dict(scope,schema='studio-v2-b25-iac/v1',source='STOCK_B25_VM_IOS0',hso2=a2,hso3=a3),
                logicalIoEvidence=dict(scope,schema='studio-v2-b25-logical-io/v1',source='STOCK_B25_VM_IO',
                    hso0=dict(rise=rise,fall=fall),fuel6040=dict(accepted=ack,lastRaw=raw,lastNativeTick=obs if ack else None))),steps,ram[0]
        else:
            raise ValueError('unexpected worker record '+tag)
    raise ValueError('too many rows in window')

def compare(exe,assets,ranges_file,worker_sha):
    exe,assets=Path(exe).resolve(strict=True),Path(assets).resolve(strict=True)
    need(sha256(exe.read_bytes()).hexdigest()==worker_sha,'worker pin mismatch')
    assert_pins(assets)
    stock=(assets/'7951.bin').read_bytes()
    ranges=[tuple(int(x,16) for x in m) for m in re.findall(r'{0x([0-9A-F]{4}),0x([0-9A-F]{4})}',Path(ranges_file).read_text())]
    need(len(ranges)==99,'invalid map body ranges')
    reports={}
    for causal in (False,True):
        seen=[]
        reference=[]
        def convert(o):
            d=(o.hso3_high_ticks-o.hso2_high_ticks)/o.span_ticks
            seen.append((o.ticket.slot,d))
            return Intent(idle=(1+d)/2)
        coordinator=Feedback(('b' if causal else 'a')*32,pinned_worker=True,
            calibration=Calibration('HYPOTHESIS:HSO3-minus-HSO2; no physical conversion',convert))
        all_rows=[];rpm=840.;steps=0;keys=Counter();pre_digest=sha256()
        with subprocess.Popen([str(exe),'stand_zero.boot.csv'],cwd=assets,stdin=subprocess.PIPE,
                              stdout=subprocess.PIPE,stderr=subprocess.PIPE,text=True,bufsize=1) as p:
            try:
                for i in range(len(SCRIPT)+TRIAL):
                    j=i-len(SCRIPT)
                    load=LOAD_BEGIN<=j<LOAD_END
                    def model(intent):
                        nonlocal rpm
                        if j<0:return Inputs(SCRIPT[i]*1000,**CONTROLS)
                        need(intent and intent.idle is not None and seen[-1][0]==i-1,'feedback absent or not one window delayed')
                        base=sum(reference)/len(reference)
                        authority=(2*intent.idle-1-base) if causal and j>LOAD_BEGIN else 0.
                        # Artificial plant; load and gains are not calibrated physical units.
                        drpm=.04*(2.5*(840-rpm)-280*int(load)+850*authority)
                        rpm=min(900,max(630,rpm+min(12,max(-12,drpm))))
                        return Inputs(round(rpm*1000),**CONTROLS)
                    t=coordinator.begin(monotonic_ns()//1_000_000,model)
                    p.stdin.write(t.inputs.wire()+'\n');p.stdin.flush()
                    v,steps,cd=fixture_view(t,p,stock,ranges,steps)
                    o=coordinator.accept(t,monotonic_ns()//1_000_000,v)
                    if i>=len(SCRIPT)-50 and j<0:
                        reference.append((o.hso3_high_ticks-o.hso2_high_ticks)/o.span_ticks)
                    all_rows.append((t.inputs.rpm_milli,cd,o.hso2_high_ticks,o.hso3_high_ticks,o.span_ticks))
                    if j<=LOAD_BEGIN:
                        pre_digest.update(repr((t.inputs,o.end,cd,o.hso2_high_ticks,o.hso3_high_ticks,o.fuel_acks,o.last_fuel_raw,o.hso0_timer_edges)).encode('ascii'))
                    keys['fuel_accepts']+=o.fuel_acks;keys['hso0_timer_edges']+=o.hso0_timer_edges
                p.stdin.write('0 0 0 0 0 0 0 0\n');p.stdin.flush()
                need(p.stdout.readline().strip()==f'OFF {coordinator.slot} {coordinator.start}' and p.wait(timeout=10)==0
                     and not p.stderr.read() and not p.stdout.read(),'worker did not close cleanly')
            except BaseException:
                p.kill();raise
            finally:
                coordinator.close()
        reports[causal]=(all_rows,keys,sum(reference)/len(reference),seen,pre_digest.hexdigest())
    a,b=reports[False],reports[True]
    pre=len(SCRIPT)+LOAD_BEGIN
    need(a[0][:pre+1]==b[0][:pre+1] and a[4]==b[4],'initial causal baseline differs')
    need(len(a[3])==len(b[3])==len(SCRIPT)+TRIAL-1,'missing delayed conversion')
    need(a[0][pre+1:]!=b[0][pre+1:],'no observed shadow divergence')
    def take(r):
        rows=r[0]
        q=[z[0]/1000 for z in rows[pre:len(SCRIPT)+LOAD_END]]
        tail=rows[len(SCRIPT)+LOAD_END-25:len(SCRIPT)+LOAD_END]
        return dict(min_model_rpm=min(q),loaded_tail_model_rpm_mean=sum(z[0] for z in tail)/25000,
           loaded_tail_cd_rpm=[min(z[1] for z in tail)*40,max(z[1] for z in tail)*40],
           learned_warm_logical_difference=r[2],counts=r[1],clean_off=True)
    assert_pins(assets)
    need(sha256(exe.read_bytes()).hexdigest()==worker_sha,'worker pin changed')
    return dict(scope='OFFLINE B25 VM + SYNTHETIC SHADOW PLANT; UNKNOWN PHYSICAL CALIBRATION',
                windows_per_run=len(SCRIPT)+TRIAL,load_slots_start_inclusive_end_exclusive=[pre,len(SCRIPT)+LOAD_END],
                feedback_delay_slots=1,identical_observations_and_inputs_through_first_loaded_step=True,pre_digest=a[4],
                frozen=take(a),live_shadow=take(b),worker_sha256=worker_sha)

if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    for field in ('worker','assets','ranges','worker_sha'):p.add_argument(field)
    a=p.parse_args()
    print(json.dumps(compare(a.worker,a.assets,a.ranges,a.worker_sha),indent=2))
