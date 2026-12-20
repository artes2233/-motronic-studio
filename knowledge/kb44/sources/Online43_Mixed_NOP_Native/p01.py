#!/usr/bin/env python3
# Run from project root with writable output path as argv[1].
import bisect,csv,hashlib,json,os,pathlib,re,shutil,subprocess,sys
R=pathlib.Path.cwd()
D=pathlib.Path(sys.argv[1]).resolve()
D.mkdir(parents=True,exist_ok=True)
def rd(p):return (R/p).read_text()
def write(p,s):(D/p).write_text(s)
client=rd('agent_online37/group_client.inc')
s=client.index(' void setup(');e=client.index(' bool issue(',s)
client=client[:s]+''' void setup(unsigned gen){
  generation=gen;
  unsigned pad=std::getenv("NOPS")?std::stoul(std::getenv("NOPS")):0;
  if(pad>2)throw std::runtime_error("NOPS range");
  for(unsigned round=0;round<5;++round){
    plan.push_back({3,2,0xfd,6,0x457c});
    for(unsigned i=0;i<pad;i++)plan.push_back({9,0,0,0});
    plan.push_back({8,0,0xfb,6});
    for(unsigned i=0;i<pad;i++)plan.push_back({9,0,0,0});
    plan.push_back({7,0,0xfc,0});
    for(unsigned i=0;i<5;i++)plan.push_back({9,0,0,0});
  }
  if(!next_snapshot())throw std::runtime_error("empty plan");
 }
'''+client[e:]
client=client.replace('request=q.cmd==6?std::vector<u8>{3,request[1],q.cmd,3}:std::vector<u8>{6,request[1],q.cmd,q.param,u8(q.address>>8),u8(q.address),3};','''request=q.cmd==3?std::vector<u8>{6,request[1],q.cmd,q.param,u8(q.address>>8),u8(q.address),3}:
            q.cmd==8?std::vector<u8>{4,request[1],q.cmd,q.param,3}:std::vector<u8>{3,request[1],q.cmd,3};''')
before='<<unsigned(request[4]*256+request[5])<<'
after='<<unsigned(request[2])<<\\x27;\\x27<<unsigned(block[2])<<\\x27;\\x27<<unsigned(request[2]==3?request[4]*256+request[5]:0)<<'.replace('\\x27',"'")
assert before in client
client=client.replace(before,after)
client=client.replace('<<unsigned(request[3])<<','<<unsigned(request[2]==3||request[2]==8?request[3]:0)<<')
write('group_client.inc',client)
main=rd('agent_online37/main.cpp').replace('response_cycle;epoch;address;length;seq;data_hex','response_cycle;epoch;command;reply;address;parameter;seq;data_hex')
write('main.cpp',main)
prior=rd('coord51/scenario_final.csv').splitlines()
lines=[r for r in prior if ';ADC;0;' not in r]
lines+=['0;ADC;0;111','23000000;ADC;0;400','36000000;ADC;0;800','51000000;ADC;0;111','65000000;ADC;0;400']
lines.sort(key=lambda r:int(r.split(';')[0]))
write('scenario.csv','\n'.join(lines)+'\n')
deps=[R/'coord47/candidate',R/'coord47/deps',R/'coord47']
subprocess.run(['g++','-O2','-fwrapv','-std=c++17',*[f'-I{x}' for x in deps],str(D/'main.cpp'),'-o',str(D/'vm')],check=True)
def rows(d,name):
    with (d/(name+'.csv')).open() as f:return list(csv.DictReader(f,delimiter=';'))
def val(r,k):return int(r[k],16)
def dec(r,k):return int(r[k])
def verify(out,n):
    logs=rows(out,'snapshot_read'); types=[3,*[9]*n,8,*[9]*n,7,9,9,9,9,9]
    assert len(logs)==5*len(types),len(logs)
    assert [val(r,'command') for r in logs]==types*5
    assert [val(r,'seq') for r in logs]==list(range(3,3+2*len(logs),2))
    w=rows(out,'wire'); ts=[dec(r,'sample_stop') for r in w]
    tx=[dec(r,'cycle') for r in rows(out,'client') if r['event']=='TX']
    all_adc=[r for r in rows(out,'adc_conversions') if val(r,'pc')==0x2b83]
    raw=[r for r in rows(out,'native_read') if 0x457c<=val(r,'address')<=0x457d]
    assert len(raw)==10
    dtc_values={0x2b10,0x2b16,0x2b1c,0x2b22,0x2b28}
    dtc=[r for r in rows(out,'dtc_read') if val(r,'pc') in dtc_values and val(r,'next')==val(r,'pc')+3]
    output=[];deltas={}; dtc_count=0; pad_fc=0; prev_response=0
    for i,r in enumerate(logs):
        cmd=val(r,'command');typ=val(r,'reply')
        p=bytes(int(k,16) for k in r['data_hex'].split())
        stop=dec(r,'response_cycle')
        j=bisect.bisect_left(ts,stop)
        j=min((v for v in (j-1,j) if 0<=v<len(ts)),key=lambda v:abs(ts[v]-stop))
        assert 0<=stop-(dec(w[j],'start')+10*dec(w[j],'bit'))<=240,(stop,w[j]) # full modeled frame boundary
        frame=w[j-(3+len(p)):j+1]
        assert bytes(dec(x,'decoded') for x in frame)==bytes([3+len(p),val(r,'seq'),typ])+p+b'\3'
        assert set(x['wire_result'] for x in frame)=={'OK'}
        first=dec(frame[0],'start'); k=bisect.bisect_left(tx,first)
        first_delta=first-(tx[k-1]+11*320) # modeled ECU frame start minus ideal final tester TX end
        assert first_delta>=0
        deltas.setdefault(f'{cmd:02x}',[]).append(first_delta)
        if cmd==3:
            a=[x for x in raw if prev_response<dec(x,'cycle')<=first]
            assert len(a)==2 and [val(x,'address') for x in a]==[0x457c,0x457d]
            assert bytes(val(x,'value') for x in a)==p
            output.append({'command':'03','response_cycle':stop,'ram457c_raw_le16':int.from_bytes(p,'little')})
        if cmd==8:
            a=[x for x in all_adc if prev_response<dec(x,'cycle')<=first]
            assert a and int.from_bytes(p,'big')==dec(a[-1],'raw10'),(p,a)
            output.append({'command':'08','response_cycle':stop,'adc0_raw10':int.from_bytes(p,'big'),'hlm_display_voltage':None,'mass_flow_kg_h':None})
        if cmd in (7,9):
            assert (typ,len(p)) in ((0xfc,5),(0x09,0)),(cmd,typ,p)
            a=[x for x in dtc if prev_response<dec(x,'cycle')<=first]
            if typ==0xfc:
                assert len(a)==5 and bytes(val(x,'value') for x in a)==p,(p,a)
                dtc_count+=1
                if i%len(types)<types.index(7) and cmd==9:pad_fc+=1
        prev_response=stop
    assert len({r['ram457c_raw_le16'] for r in output if 'ram457c_raw_le16'in r})>=2,output
    assert len({r['adc0_raw10'] for r in output if 'adc0_raw10'in r})>=2,output
    sm=(out/'summary.txt').read_text()
    for v in ('status=client_done','software_resets=0',' wd=0 ',' overruns=0 ',' collisions=0 ','ROM_check=PASS'):assert v in sm,sm
    return {'replies':len(logs),'fc_records':dtc_count,'padding_fc_records':pad_fc,
            'first_response_vm_cycles':{k:[min(v),max(v)] for k,v in deltas.items()},'observations':output}
res={}
for rom,binf in [('b20','stock25/b20/7951.bin'),('b25','stock25/b25/7951.bin'),('cfaf','temp_audit/7951.bin')]:
    for n in range(3):
        k=f'{rom}_nop{n}'; out=D/k
        with (D/(k+'.session')).open('w') as err:
            subprocess.run([str(D/'vm'),str(R/binf),str(R/'temp_audit/mask.bin'),str(D/'scenario.csv'),str(out),'11500000','0','0','16'],env=dict(os.environ,NOPS=str(n)),check=True,stdout=subprocess.DEVNULL,stderr=err)
        res[k]=verify(out,n)
        # Keep compact evidence, plus actual ADC diagnostic conversions only.
        rows_adc=[r for r in rows(out,'adc_conversions') if val(r,'pc')==0x2b83]
        with (out/'adc_diag.csv').open('w') as f:
            writer=csv.DictWriter(f,('cycle','pc','command','selector','raw10'),delimiter=';');writer.writeheader();writer.writerows(rows_adc)
        for p in out.iterdir():
            if p.name not in {'adc_diag.csv','native_read.csv','snapshot_read.csv','wire.csv','client.csv','summary.txt','dtc_read.csv','lifecycle.csv'}:p.unlink()
        write('report.json',json.dumps(res,indent=2)+'\n')
        print(k,res[k],flush=True)
