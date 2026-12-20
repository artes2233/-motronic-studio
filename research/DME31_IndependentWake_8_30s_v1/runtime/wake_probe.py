#!/usr/bin/env python3
"""Private model-only start and exact read probe. Does not connect to any serial device."""
import csv,hashlib,json,os,subprocess,sys,tempfile,threading,pathlib,re
from types import MappingProxyType
import run_dme31_vm30_seven as vm
from normal_profile import NormalDME31
ROOT=vm.ROOT; sha=lambda b:hashlib.sha256(b).hexdigest()
dump=lambda x:(json.dumps(x,sort_keys=True,separators=(',',':'))+'\n').encode('ascii')
def need(x,m):
    if not x:raise ValueError(m)
class ReadIat(NormalDME31):
    queries=MappingProxyType({'iat_selector7':NormalDME31.queries['iat_selector7']})

def supervise(exe,tape,out):
    out.mkdir()
    env={'LC_ALL':'C','PATH':os.getenv('PATH',os.defpath)}
    traces=[]; tx=[]; fence=object()
    a=ReadIat(tx.append,first_timeout=26_000_000,inter_timeout=600_000,profile='bosch_405_verified_family')
    a.begin_observed_wake(0,fence,idle_confirmed=True)
    ident=[]; rows=[]; close=None; reason=None; code=None
    with (out/'native.txt').open('w+') as f:
        p=subprocess.Popen([str(exe),str(tape)],text=True,stdin=subprocess.PIPE,stdout=subprocess.PIPE,stderr=f,
                            cwd=ROOT,env=env,preexec_fn=vm.limits)
        timer=threading.Timer(25,p.kill);timer.start()
        try:
            for line in p.stdout:
                k,v=line.split()
                if k=='CLOSED':
                    code=p.wait(timeout=2)
                    need(code==0 and len(rows)==1,'UNCLEAN_POSITIVE_CONTROL')
                    close=int(v);break
                t,b=int(k),int(v);tx.clear()
                if a.state!='FENCED':
                    a.receive(t,b,fence)
                    if a.identity and not ident:ident=[t,a.identity.hex()]
                    if a.state=='READY':
                        if a.completed==0:need(a.request_read(t,'iat_selector7'),'SAFE_NAMED_QUERY')
                        else:
                            state,val=a.observation(t,'iat_selector7',max_age=0)
                            need(state=='FRESH' and val.epoch==1 and not rows,'ONLY_ONE_COMPLETE_NAMED_REPLY')
                            rows.append({'raw10':val.values['raw'].value,'completed_tick':t,'data_hex':val.payload.hex()})
                            need(a.request_close(t),'NORMAL_CLOSE')
                send=tx[0] if tx else -1
                need(len(tx)<=1,'NO_GENERIC_COMMAND_QUEUE')
                traces.append([t,b,send,3200 if send>=0 else 0])
                print(send,3200,int(a.state=='FENCED'),file=p.stdin,flush=True)
            if close is None:code=p.wait(timeout=2)
        except Exception as ex:reason=str(ex)
        finally:
            timer.cancel()
            if p.poll() is None:p.kill()
            p.wait(timeout=5);p.stdout.close();p.stdin.close()
    f=(out/'native.txt').read_text()
    (out/'tape.csv').write_bytes(tape.read_bytes())
    pfx=out/'wire.json';pfx.write_bytes(dump(traces))
    samples=[]
    for t in f.splitlines():
        z=t.split(',')
        if z[0] in ('POLL_BASELINE','POLL_PASSIVE') and len(z)==4:samples.append([z[0],int(z[1]),int(z[2]),int(z[3])])
    o={'identity':ident,'rows':rows,'close_tick':close,'native_exit':code,'why':reason,'wire_bytes':len(traces),
       'first_wire_tick':traces[0][0] if traces else None,'sample_count':len(samples),
       'first_sample':samples[0] if samples else None,'last_sample':samples[-1] if samples else None,
       'wire_sha256':sha(pfx.read_bytes()),'tape_sha256':sha(tape.read_bytes())}
    (out/'result.json').write_bytes(dump(o));return o

def build(tmp,mode):
    old=(ROOT/'ecu.cpp').read_bytes()
    need(sha(old)==vm.VM_PIN['ecu.cpp'],'ORIGINAL_NATIVE_VM30_WRAPPER')
    def edit(b,a,c):
        need(b.count(a)==1,'ONE_SOURCE_REWRITE');return b.replace(a,c)
    hook=b'''  auto old=c.input_bus[0x40];
  if(pc==0x2fae){
   if(c.mem[0x4518]==255&&c.mem[0x4519]==255&&!c.mem[0x46b5])started=true;
   if(started){unsigned bit=samples++/20;c.input_bus[0x40]=1+(bit==0?0:bit>=9?1:(0x10>>(bit-1))&1);}
  }
  step(c);
  if(pc==0x2fae)c.input_bus[0x40]=old;'''
    if mode=='baseline':
        new=edit(old,b'  step(c);\n  if(pc==0x2fae)c.input_bus[0x40]=old;',
           b'  if(pc==0x2fae&&started&&samples<=230) std::cerr<<"POLL_BASELINE,"<<c.cycles<<","<<samples-1<<","<<int(c.input_bus[0x40])-1<<"\\n";\n  step(c);\n  if(pc==0x2fae)c.input_bus[0x40]=old;')
    else:
        new=edit(old,hook,b'''  if(pc==0x2fae&&samples<360){
   std::cerr<<"POLL_PASSIVE,"<<c.cycles<<","<<samples++<<","<<int(c.input_bus[0x40])-1<<"\\n";
  }
  step(c);''')
        need(b'0x4518' not in new and b'c.input_bus[0x40]=old' not in new,'NO_POST_RESET_PC_GATE_OR_WAKE_WRITES')
    new=edit(new,b'c.cycles<265000000',b'c.cycles<33000000')
    code=tmp/(mode+'.cpp');code.write_bytes(new);exe=tmp/mode
    subprocess.run(['g++','-O2','-std=c++17','-fwrapv','-I'+str(ROOT),str(code),'-o',str(exe)],
                   cwd=ROOT,env=vm.ENV,timeout=40,capture_output=True,check=True)
    return exe,sha(new)

def tape(path,edges=()):
    prior=vm.drive.phases
    try:
        vm.drive.phases=[(s,3000,b,c,d,e) for s,_,b,c,d,e in prior]
        vm.drive.generate(path)
    finally:vm.drive.phases=prior
    rows=[]
    for t,k,i,v in (l.split(';') for l in path.read_text().splitlines()):
        t=int(t); i=int(i); v=int(v)
        if t>33_100_000 or k in ('ADC','MUX') and t>=vm.WIN:continue
        rows.append((t,k,i,v))
    for t,logical in edges:
        rows.append((t,'BUS',24640,logical))
    path.write_text(''.join(f'{t};{k};{i};{v}\n' for t,k,i,v in sorted(rows,key=lambda z:z[0])))

if __name__=='__main__':
    vm.pins()
    root=pathlib.Path(sys.argv[1]).resolve();root.mkdir(mode=0o700,exist_ok=False)
    with tempfile.TemporaryDirectory(prefix='dme31-wake-source-') as scratch:
        d=pathlib.Path(scratch); exe,source=build(d,'baseline')
        t=d/'base_events.csv';tape(t)
        b=supervise(exe,t,root/'trace_baseline')
        print(json.dumps({'wrapper_sha':source,**b},ensure_ascii=False))
