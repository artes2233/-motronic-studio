#!/usr/bin/env python3
'''File-only acceptance of warm candidate bench profiles; no new VM run.'''
import csv,json,re,hashlib,sys
from pathlib import Path
from collections import Counter
def records(path):
    with path.open() as f:return list(csv.DictReader(f,delimiter=';'))
def read(p,display,rom):
    obj=json.loads((p/'warm_run.json').read_text());conf=obj['config'];kind=obj['fixture']
    assert conf['rpm_nominal']==700 and conf['duration_model_cycles']==48000000
    assert obj['status']=='complete' and obj['native_exit_code']==0 and 'ROM_check=PASS' in obj['summary']
    for k in ('resets=0','watchdog=0','HSI_lost=0','HSO_overwrite=0','overruns=0','collisions=0'):
        assert k in obj['summary']
    raw=conf['adc_raw10'];assert raw[2:4]==[80,800]
    mt,ch=obj['mux_raw10'],display['ntc']
    assert mt[:2]==[715,206] and [ch[k] for k in mt[:2]]==[22,90]
    adc=records(p/'adc_conversions.csv')
    for sel,x in enumerate(mt[:2]):
        a=[int(r['raw10']) for r in adc if int(r['command'])&7==7 and int(r['selector'])==sel]
        assert len(a)>100 and set(a)=={x}
    for idx in (0,2,3):
        assert {int(r['raw10']) for r in adc if int(r['command'])&7==idx}=={raw[idx]}
    pub=records(p/'mux_publications.csv')
    for sel,addr,x in ((0,'463c',mt[0]),(1,'463d',mt[1])):
        a=[r for r in pub if int(r['selector'])==sel and r['address']==addr]
        assert len(a)>100 and all(r['pc']=='dae4' and int(r['stored_raw8'])==x>>2 for r in a)
    # Independent native EEFCh calibration: decode stock axis and interpolate signed Q8.8.
    table=rom[0x6efc:0x6f1c];assert table[:2]==bytes((0x27,15))
    nodes=[256-sum(table[i+2:17]) for i in range(15)];ys=table[17:32]
    def ntc(raw8):
        k=next(i for i in range(14) if nodes[i]<=raw8<nodes[i+1])
        num=(ys[k+1]-ys[k])*256*(raw8-nodes[k]);frac=abs(num)//(nodes[k+1]-nodes[k])
        return (ys[k]*256+(-frac if num<0 else frac))>>8
    expected_d0,expected_d4=map(ntc,(mt[0]>>2,mt[1]>>2))
    assert (expected_d0,expected_d4)==(94,182)
    temp=records(p/'temperature_consumers.csv')
    assert {'90df','913e','913b','91aa'}<={r['pc'] for r in temp}
    assert {int(r['raw']) for r in temp if r['pc']=='913b'}=={expected_d0}
    assert {int(r['raw']) for r in temp if r['pc']=='91aa'}=={expected_d4}
    tr=records(p/'trace.csv');steady=[r for r in tr if int(r['cycles'])>=36000000]
    rawspeed={int(r['4472']) for r in steady};seq={int(r['CD']) for r in steady}
    assert rawspeed<={2799,2800} and seq=={17}
    speeds=[r for r in records(p/'speed.csv') if r['pc']=='e05b' and int(r['cycle'])>=36000000]
    assert len(speeds)>20 and {int(r['word4472_raw']) for r in speeds}==rawspeed
    off=0x6bfc+2*(raw[0]>>2);lut=int.from_bytes(rom[off:off+2],'little')
    assert {int(r['457C']) for r in steady}=={lut} and {int(r['R8C']) for r in steady}=={lut}
    assert {int(r['D0']) for r in steady}=={expected_d0} and {int(r['D4']) for r in steady}=={expected_d4}
    idle=records(p/'idle_gate.csv')
    assert idle
    on=[r for r in idle if (int(r['b6'])&2) and not (int(r['old_b6'])&2) and int(r['w4472'])>0 and int(r['point'],16)>=0x8000]
    phase=[r for r in idle if r['point']=='e1cb' and (int(r['a8'])&64)]
    packets=[r for r in records(p/'exchange.csv') if r['length']=='5']
    assert packets and all(int(r['word_le_raw'])==int.from_bytes(bytes.fromhex(r['data_hex'])[-2:],'little') for r in packets)
    print(kind,'E05B count',len(speeds),'4472',sorted(rawspeed),'CD',seq,'DIOLUM RPM display',next(iter(seq))*40,
          'native IAT/D0',Counter(r['D0'] for r in steady),'ECT/D4',Counter(r['D4'] for r in steady),
          'B6',Counter(r['B6'] for r in steady),'A8.6 samples',sum(bool(int(r['A8'])&64) for r in steady),
          'MAF LUT',lut,'R8C',Counter(r['R8C'] for r in steady),'MAF fallback samples',sum(bool(int(r['4006'])&4) for r in steady),
          'raw board count/last',len(packets),packets[-1]['word_le_raw'])
    if kind in ('warm700','flow700'):
        expected_load,expected_width=((3478,3479),(3511,3512)) if lut==112 else ((5093,5094),(5142,5143))
        assert {int(r['B6']) for r in steady}=={2} and {int(r['B6'])&2 for r in steady}=={2}
        assert all(int(r['4006'])==int(r['400E'])==int(r['BD'])==0 for r in steady)
        assert (on[0]['cycle'],on[0]['point'],on[0]['next'])==('413912','c247','c24a')
        assert {int(r['44CE']) for r in steady}==set(expected_load)
        assert {int(r['44D8']) for r in steady}==set(expected_width)
        assert {int(r['D2']) for r in steady}=={min(expected_load)//50}
        assert {int(r['A8']) for r in steady}=={1} and {int(r['A9']) for r in steady}=={0}
        assert {int(r['46D0']) for r in steady}=={0} and {int(r['46D1']) for r in steady}=={0}
        print('Nominal idle states: 44CE/44D8 raw',expected_load,expected_width,'last board frame',packets[-1]['data_hex'])
    if on:print('Observed native idle bit set',on[0])
    if phase:print('Observed phase acquisition witness',phase[0])
    print('Final', {k:tr[-1][k] for k in ('A8','A9','4006','400E','400F','B6','B7','D0','D4','44D8','46D0','46D1')})
    return obj
a=Path(sys.argv[1]);b=Path(sys.argv[2]);display=json.loads(Path(sys.argv[3]).read_text());rom=Path(sys.argv[4]).read_bytes()
assert display['sha256']=='e92eeb2b994374e2b6621f5ae73211724488f38ccac21206eea9a2353e5ee47b'
assert hashlib.sha256(rom).hexdigest()=='57302f5be00760fae50a1a4e033a19ba7206b0709201f44d5e21f086f4536822'
ar,br=(list((p/'scenario.csv').read_text().splitlines()) for p in (a,b))
assert len(ar)==len(br) and [(x,y) for x,y in zip(ar,br) if x!=y]==[('0;ADC;0;190','0;ADC;0;244')]
x,y=read(a,display,rom),read(b,display,rom)
if len(sys.argv)>5:read(Path(sys.argv[5]),display,rom)
print('PASS pinned synthetic warm-idle bench checks; phase and idle reported as observed, no on-car temperature/sensor/RPM claim')

