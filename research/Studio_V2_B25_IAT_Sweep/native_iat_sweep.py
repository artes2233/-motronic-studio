"""Matched IAT-only sweep and sham on exact stock B25 Linux worker; not Windows Studio/AppContainer or a physical ECU."""
from collections import Counter
from hashlib import sha256
from pathlib import Path
import argparse
import json
import re
import statistics
import subprocess

if not __debug__:
    raise RuntimeError('Run with input, trace and OFF assertions enabled')

PINS = {
    '7951.bin': '57302f5be00760fae50a1a4e033a19ba7206b0709201f44d5e21f086f4536822',
    'mask.bin': '5923ed1baf97bf52dcd9b01f62e9414239412af846ad310ae63c539a473e61b8',
    'normal_dme31.json': 'fdfaf316ae5ef8a31e0e59ce77fb63403aed41e9385a45f83698edb91124cf60',
    'stand_zero.boot.csv': '416c503e269afee9b76a0995add82b8be6dce378fbaf6ba2fc8c5375ad69eb83',
}

def run(worker, assets, ranges_file, *, sham=False):
    def pins():
        for name, expected in PINS.items():
            assert sha256((assets / name).read_bytes()).hexdigest() == expected, name
    pins()
    stock = (assets / '7951.bin').read_bytes()
    ranges = [(int(first,16),int(last,16),base) for first,last,base in
              re.findall(r'{0x([0-9A-F]{4}),0x([0-9A-F]{4})}, // ([0-9A-F]{4})',ranges_file.read_text())]
    assert len(ranges)==99
    ntc = json.loads((assets/'normal_dme31.json').read_bytes())['ntc']
    assert len(ntc)==1024
    adc_temp = lambda t:min(range(1024),key=lambda i:abs(ntc[i]-t))
    assert all(abs(ntc[adc_temp(t)]-t) <= 2 for t in (-30,20,82,90))
    curve = [('boot',0,100,126,20)]*48+[('boot',160,100,126,20)]*30+[('boot',270,100,126,20)]*60
    temperatures = (20,20 if sham else -30,20 if sham else 90,20)
    segments = [(label,1800,315,520,t) for label,t in zip(('A1','COLD','HOT','A2'),temperatures)]
    for label,rpm,tps,maf,iat in segments:
        curve.extend([(label,rpm,tps,maf,iat)]*520)
    inp = ''.join(f'1 {n*1000} {maf} {tps} 811 360 {adc_temp(iat)} {adc_temp(82)}\n'
                  for _,n,tps,maf,iat in curve)+'0 0 0 0 0 0 0 0\n'
    p = subprocess.run([str(worker),'stand_zero.boot.csv'],cwd=assets,input=inp,text=True,capture_output=True,timeout=240)
    assert p.returncode==0 and not p.stderr, (p.returncode,p.stderr[-400:])
    counts=Counter()
    receipt=Counter()
    phase={label:[] for label,*_ in segments}
    phase_maps={label:Counter() for label,*_ in segments}
    pending={}
    slot=0
    prev=0
    prev_steps=0
    off=False
    for line in p.stdout.splitlines():
        assert not off,'records after OFF'
        fields=line.split()
        if fields[0]=='H':
            assert len(fields)==7
            mid,count,tick,pc,addr,raw=map(int,fields[1:])
            assert 1<=mid<=99 and mid not in pending and 1<=count<=360000 and 0<=pc<=65535
            start,end,_=ranges[mid-1]
            assert start<=addr<end and stock[addr-32768]==raw
            pending[mid]=(count,tick)
        elif fields[0]=='S':
            assert slot<len(curve) and len(fields)==15
            ix,start,end,steps,echo,hits,*values=map(int,fields[1:])
            label,n,tps,maf,iat=curve[slot]
            assert ix==slot and start==prev and steps>prev_steps and echo==n*1000
            assert (slot+1)*480000<=end<(slot+1)*480000+200
            assert hits==len(pending) and all(0<=u<=255 for u in values)
            for mid,(count,tick) in pending.items():
                assert start<=tick<end
                counts[mid]+=count
                receipt[mid]+=1
            if label in phase and len(phase[label])>=420:
                phase_maps[label].update(pending.keys())
            pending.clear()
            if label in phase:phase[label].append((values[0]*40, values[1], values[4] | (values[5]<<8), values[3], values[2]))
            prev,prev_steps=end,steps
            slot+=1
        elif fields[0]=='OFF':
            assert fields==['OFF',str(len(curve)),str(prev)] and slot==len(curve) and not pending
            off=True
        else:
            raise AssertionError('unknown record')
    assert off and prev/12000000>60
    f0fc=next(i for i,(_,_,h) in enumerate(ranges,1) if h=='F0FC')
    pins()
    summaries={}
    for name,target,tps,maf,iat in segments:
        tail=phase[name][-100:]
        assert len(tail)==100
        rpm=[sample[0] for sample in tail]
        median=statistics.median(rpm)
        assert abs(median-target)<=80, (name,median,target)
        summaries[name]={'input_rpm_command':target,'input_adc2':tps,'input_adc0':maf,
            'input_iat_c':iat,'input_mux0':adc_temp(iat),'input_iat_table_c':ntc[adc_temp(iat)],'input_ect_c':82,'input_mux1':adc_temp(82),'input_ect_table_c':ntc[adc_temp(82)],
            'final_100_cd_rpm_min':min(rpm),'final_100_cd_rpm_max':max(rpm),'final_100_cd_rpm_median':median,
            'd2_raw_median':statistics.median(sample[1] for sample in tail),
            'fuel_word_raw_median':statistics.median(sample[2] for sample in tail),
            'ae_raw_distribution':dict(sorted(Counter(sample[3] for sample in tail).items())),
            'd4_raw_distribution':dict(sorted(Counter(sample[4] for sample in tail).items())),
            'fuel_word_raw_span':[min(sample[2] for sample in tail),max(sample[2] for sample in tail)],
            'map_windows':dict(sorted(phase_maps[name].items()))}
    return dict(scope='LINUX_EXACT_STOCK_VM_WORKER_ONLY',windows=slot,native_tick=prev,model_seconds=prev/12000000,
                map_ids_observed=len(counts),map_window_receipts=sum(receipt.values()),f0fc_id=f0fc,
                f0fc_windows=receipt[f0fc],segments=summaries,exit_code=0,off_confirmed=off)

if __name__=='__main__':
    ap=argparse.ArgumentParser(description=__doc__)
    for n in ['worker','assets','ranges_file']:ap.add_argument(n,type=Path)
    args=ap.parse_args()
    paths=[getattr(args,k).resolve(strict=True) for k in ('worker','assets','ranges_file')]
    trial,sham=run(*paths),run(*paths,sham=True)
    assert trial['segments']['A1']==sham['segments']['A1']
    print(json.dumps(dict(trial=trial,sham=sham),indent=2))
