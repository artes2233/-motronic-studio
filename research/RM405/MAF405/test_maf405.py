from pathlib import Path
from tempfile import TemporaryDirectory
import json,sys,subprocess,struct,xml.etree.ElementTree as ET
from maf405 import fit, monotone
assert fit([(1,51),(2,102),(3,153),(4,204)])[:2]==(51,0)
assert monotone([2,4,3,6])==[2,3.5,3.5,6]
root=Path(__file__).resolve().parent
with TemporaryDirectory() as d:
    p=Path(d)
    def put(n,s):
        (p/n).write_text(s,encoding="utf8")
    def run(*args,fail=False):
        r=subprocess.run([sys.executable,str(root/'maf405.py'),*args],cwd=p,capture_output=True,encoding='utf8',env={**__import__('os').environ,'PYTHONUTF8':'1'})
        if fail:
            assert r.returncode!=0
            return
        assert r.returncode==0,r.stderr
        report=json.loads(r.stdout)
        q=p/'result'/report['status']
        t=json.loads(q.with_suffix('.json').read_text())
        assert len(t)==256 and t==sorted(t)
        assert bytes.fromhex(q.with_suffix('.hex').read_text())==struct.pack('<256H',*t)
        ET.parse(p/'result/curve.svg')
        return t,report
    ref,_=run()
    assert struct.pack('<256H',*ref)==(root/'reference512.bin').read_bytes()
    put('divider.csv','volts;adc\n1;51\n2;102\n3;153\n4;204\n')
    put('donor.csv','volts;raw\n'+''.join(f'{i};{ref[i*51]}\n' for i in range(1,5)))
    t,j=run('--divider','divider.csv','--donor','donor.csv','--dnew','70','--ddonor','70')
    assert j['donor_adc']=='51–204' and t[102]==ref[102]
    def log(mode):
        put('log.csv','time;rpm;tps;maf_adc;ect;afr;afr_target;mode;tl_model\n'+''.join(
        f'{n/5:.2f};1500;20;{i};{60 if a==0 else 90};{22 if a==1 else 17 if a==13 else 13 if i<100 else 15};14;{mode};{ref[i]}\n'
        for n,(i,a) in enumerate((i,a) for i in list(range(50,75))+list(range(110,135)) for a in range(15))))
    log("maf")
    t,j=run('--log','log.csv')
    assert t[60]<ref[60] and t[120]>ref[120] and t[90]==ref[90]
    assert all(j['rejected'][k]>0 for k in ['outliers','cold','afr'])
    log('alpha')
    assert run('--log','log.csv')[0]==ref
    assert run('--log','log.csv','--alpha',str(1/1500))[0]==t
    put('tl.csv','rpm;tps;tl_model\n1000;10;100\n1000;30;200\n2000;10;200\n2000;30;300\n'.replace('\\\n','\n'))
    _,j=run('--log','log.csv','--alpha',str(1/1500),'--tl-map','tl.csv')
    assert j['accepted']>0
    put('k.csv','utc;op;rpm_x4;tps;maf_adc;coolant;aem_afr;aem_age_ms;flags4006;maf_avg\n'+''.join(f'2026-01-01T00:00:{i:02d}Z;0;6000;12;60;50;13;{400 if i==0 else 10};0;50\n' for i in range(12)))
    run('--log','k.csv','--target','14',fail=True)
    put('ect.csv','coolant;ect\n40;80\n60;100\n')
    _,j=run('--log','k.csv','--target','14','--ect-map','ect.csv')
    assert j['accepted']==10 and j['rejected']['invalid']==1
print('OK: reference, LE, SVG, divider, donor, rich/lean, rejection, Alpha-N, K7951')
