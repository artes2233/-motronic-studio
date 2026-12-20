#!/usr/bin/env python3
"""Stock VM30 read-only IAT vs ECT, two separate model MUX inputs."""
from __future__ import annotations
import csv,hashlib,json,os,pathlib,struct,subprocess,sys,tempfile
from types import MappingProxyType
import run_dme31_vm30_seven as vm
from normal_profile import NormalDME31,META
SHA=lambda b:hashlib.sha256(b).hexdigest()
def require(b,s):
    if not b:raise ValueError(s)
def asjson(x):return (json.dumps(x,ensure_ascii=True,sort_keys=True,separators=(',',':'))+'\n').encode('ascii')
ROOT=vm.ROOT
IAT='STATUS_AN_LUFTTEMPERATUR'
ECT='STATUS_MOTORTEMPERATUR'
SV=(25_600_000,33_600_000)
EXPECTED={
 'A1':{'IAT':[840],'ECT':[852]},
 'A2':{'IAT':[840],'ECT':[852]},
 'IAT_step':{'IAT':[620,840],'ECT':[852]},
 'ECT_negative':{'IAT':[840],'ECT':[710,852]}
}
class TempOnly(NormalDME31):
    queries=MappingProxyType({k:NormalDME31.queries[k] for k in ('iat_selector7','ect_selector8')})
def exact_job():
    vm.pins()
    raw=(ROOT/'DME31.prg').read_bytes()
    need=lambda b,s:require(b,s)
    dec=raw[:160]+bytes(x^247 for x in raw[160:])
    u=lambda dd,p:struct.unpack_from('<I',dd,p)[0]
    q=u(raw,0x88)
    tab={dec[i:i+64].split(b'\0',1)[0].decode('ascii'):u(dec,i+64) for i in range(q+4,q+4+68*u(raw,q),68)}
    require(len(tab)==34 and all(tab[key]==META['relevant_job_offsets'][key] for key in (IAT,ECT)),'NAMED_JOBS_FROM_EXACT_PRG')
    for key,n in [('Ansauglufttemp',7),('Motortemperatur',8)]:
        row=META['matrix'][key]
        require(row['QUELLE']=='ADC' and int(row['ZELLE'],16)==n and row['ORD']=='HL' and row['TYP']=='2','ORDINARY_TEMPERATURE_FORMAT')
    return {key:tab[key] for key in (IAT,ECT)}
def make_tape(out,role):
    a=vm.drive.phases
    try:
        vm.drive.phases=[(s,3000,b,c,d,e) for s,_,b,c,d,e in a]
        vm.drive.generate(out)
    finally:vm.drive.phases=a
    lines=[]
    for t,k,i,v in (x.split(';') for x in out.read_text().splitlines()):
        t=int(t);i=int(i);v=int(v)
        if t>vm.END+4_000_000:continue
        if k in ('ADC','MUX') and t>=vm.WIN:continue
        require(k in ('BOARD','P23','HSI','ADC','MUX'),'ONLY_SCHEDULED_VIRTUAL_INPUT_EVENTS')
        lines.append((t,k,i,v))
    lines.extend(((vm.WIN,'MUX',0,840),(vm.WIN,'MUX',1,852)))
    events=[]
    if role in ('IAT_step','ECT_negative'):
        i=0 if role=='IAT_step' else 1
        for t,v in zip(SV,(620,840) if i==0 else (710,852)):
            lines.append((t,'MUX',i,v));events.append({'tick':t,'input':f'MUX{i}','raw':v})
    out.write_text(''.join(f'{t};{k};{i};{v}\n' for t,k,i,v in sorted(lines,key=lambda z:z[0])))
    return events
def main(out):
    jobs=exact_job()
    out.mkdir(mode=0o700,exist_ok=False)
    vm.KEYS={'iat_selector7':(IAT,'raw','display','MUX0'),'ect_selector8':(ECT,'raw','display','MUX1')}
    vm.COUNT=16;vm.END=vm.WIN+vm.STEP*vm.COUNT;vm.BASE={'MUX0':840,'MUX1':852}
    vm.LocalStatus=TempOnly;vm.make_tape=make_tape
    result={}
    with tempfile.TemporaryDirectory(prefix='stock-dme31-iat-') as tmp:
        exe=pathlib.Path(tmp)/'ecu'
        subprocess.run(['g++','-O2','-std=c++17','-fwrapv',ROOT/'ecu.cpp','-o',exe],cwd=ROOT,env=vm.ENV,timeout=35,check=True,capture_output=True)
        for role,v in EXPECTED.items():
            vm.make_tape=lambda path,_control,key=role: make_tape(path,key)
            z=vm.single(out,role,exe,role)
            counts={k:sorted({r['raw'] for r in z['rows'] if r['job']==n}) for k,n in [('IAT',IAT),('ECT',ECT)]}
            r={'status':z['status'],'jobs':counts,'counts':{n:sum(x['job']==n for x in z['rows']) for n in (IAT,ECT)},
               'close_tick':z['close_tick'],'native_wire_entries':len(z['wire']),
               'capture_hash':SHA((out/role/'run.json').read_bytes()),'input_tape_hash':z['tape_sha256']}
            result[role]=r;print(json.dumps({'case':role,**r}),flush=True)
            require(z['status']=='PASS' and counts==v and all(n==8 for n in r['counts'].values()),'EXACT_IAT_ECT_CONTROL_OR_TRANSPORT '+role)
    require(result['A1']==result['A2'],'A_A_BYTE_REPEAT')
    ck=out/'receipt.json'
    ck.write_bytes(asjson({'status':'PASS_NATIVE_IAT_ECT_SEPARATE_VIRTUAL_INPUTS','runs':result,
      'firmware':vm.ROM,'mask':vm.MASK,'normal_PRG':vm.PRG,'PRG_job_directory':jobs,
      'scope':'VIRTUAL_ONLY; synthetic wake of VM30; software display not physical sensor mapping',
      'native_emulator_sha':vm.VM_PIN['ecu.cpp'],'new_VM_sessions':4,'physical_sessions':0}))
    print('CAPTURE_RECEIPT_SHA256',SHA(ck.read_bytes()))
if __name__=='__main__':main(pathlib.Path(sys.argv[1]).resolve())
