#!/usr/bin/env python3
"""Build and run a separate stock-VM external-MUX runtime proof. No ECU I/O."""
import argparse, csv, hashlib, json, subprocess
from pathlib import Path

H=36_000_000
AT=18_000_000
PINS={
    'live.cpp':'5fd83b6f8b6639a707cb8a7b85a49fd07e5b22a65c471c92c6d466d14c3ac7f5',
    'core58.inc':'9b187a44bfdc9a9ef85ead280b9c55b713756470071bd056a277cbcff9e7c963',
    'board.inc':'43dccd6ef6a438e6463002542cb2c17f35a0d325111331a8c3b0534151f07a9b',
    'tape':'86f955220e8755488cc237c6e5392763c8af954d198df59e19954870ff4fa93a',
    'rom':'57302f5be00760fae50a1a4e033a19ba7206b0709201f44d5e21f086f4536822',
    'mask':'5923ed1baf97bf52dcd9b01f62e9414239412af846ad310ae63c539a473e61b8',
}
def sha(p):
    return hashlib.sha256(p.read_bytes()).hexdigest()

def build(src):
    def edit(old,new):
        nonlocal src
        if src.count(old)!=1:
            raise RuntimeError(f'Patch anchor count {src.count(old)}: {old!r}')
        src=src.replace(old,new,1)
    edit('static ofstream adc_out,write_out,step_out;',
         'static ofstream adc_out,write_out,step_out,mux_publish,mux_consumers,select_out;')
    edit('vector<AdcEvent> q;array<AdcEvent,8> active{};',
         'vector<AdcEvent> q;array<AdcEvent,16> active{}; // ids0..7 ADC,8..15 MUX')
    edit('array<u64,8> seen_cycle{};array<unsigned,8> seen_raw{};array<bool,8> seen{};',
         'array<u64,16> seen_cycle{};array<unsigned,16> seen_raw{};array<bool,16> seen{};')
    edit('   apply_event(d,Change{e.at,"ADC",e.ch,e.raw});\n   e.applied=d.cycles;last=e;++applied;\n   event("APPLIED",e,d.cycles,d.analog[e.ch],d.PPC);',
         '   const bool mux=e.ch>=8; const unsigned i=e.ch&7;\n'
         '   apply_event(d,Change{e.at,mux?"MUX":"ADC",i,e.raw});\n'
         '   e.applied=d.cycles;last=e;++applied;\n'
         '   event("APPLIED",e,d.cycles,mux?d.mux_analog[i]:d.analog[i],d.PPC);')
    edit(' if(live_adc)live_adc->sample(t,p,c&7,v);',
         ' if(live_adc){const unsigned ch=c&7;\n'
         '  if(sel < -1 || sel > 7)throw runtime_error("bad model selector");\n'
         '  live_adc->sample(t,p,ch==7&&sel>=0?8+unsigned(sel):ch,v);\n'
         ' }')
    edit('static void write_record(u64 t,u16 p,u16 a,u8 v,bool wr){',
         'static void select_record(u64 t,u16 p,u16 a,u8 v){\n'
         " select_out<<dec<<t<<';'<<hex<<p<<';'<<a<<dec<<';'<<unsigned(v)<<'\\n';\n"
         '}\nstatic void write_record(u64 t,u16 p,u16 a,u8 v,bool wr){')
    edit(' c.device_reset();c.mux_enabled=false;c.uart_factor=16;c.echo=false;',
         ' c.device_reset();c.mux_enabled=true;c.uart_factor=16;c.echo=false;\n'
         ' mux_publish.open(dir/"mux_publications.csv");mux_publish<<"cycle;pc;selector;address;stored_raw8;packed_hi\\n";\n'
         ' mux_consumers.open(dir/"temperature_consumers.csv");mux_consumers<<"cycle;pc;address;raw\\n";\n'
         ' select_out.open(dir/"mux_select.csv");select_out<<"cycle;pc;address;value\\n";c.mux_observer=select_record;\n'
         ' if(!mux_publish||!mux_consumers||!select_out)throw runtime_error("MUX trace open");')
    edit('  if(c.PPC==p){\n   if(p==0xe05b',
         '  if(c.PPC==p){\n'
         '   if(p==0xdae4){auto a=w(0x44);if(a==0x463c||a==0x463d||a==0x4644||a==0x463f||a==0x463e||a==0x4640||a==0x4624)\n'
         "    mux_publish<<dec<<t<<';'<<hex<<p<<dec<<';'<<c.mux_sel<<';'<<hex<<a<<dec<<';'<<r(a)<<';'<<unsigned(c.adc_result>>8)<<'\\n';}\n"
         '   if(p==0x90df||p==0x913e||p==0x913b||p==0x91aa){\n'
         '    auto a=p==0x90df?0x463c:p==0x913e?0x463d:p==0x913b?0x00d0:0x00d4;\n'
         "    mux_consumers<<dec<<t<<';'<<hex<<p<<';'<<a<<dec<<';'<<(p==0x90df||p==0x913e?r(0x27):r(a))<<'\\n';\n"
         '   }\n   if(p==0xe05b')
    edit('   cout<<"]}\\n"<<flush;',
         '   cout<<"],\\"mux_model\\":true,\\"mux\\":[";\n'
         '   for(unsigned ch=0;ch<8;++ch){\n'
         "    if(ch)cout<<',';\n"
         '    cout<<"{\\"slot\\":"<<ch<<",\\"external_raw10\\":"<<c.mux_analog[ch]<<",\\"sample_raw10\\":";\n'
         '    if(sensor.seen[ch+8])cout<<sensor.seen_raw[ch+8]<<",\\"sample_cycle\\":"<<sensor.seen_cycle[ch+8];\n'
         '    else cout<<"null,\\"sample_cycle\\":null";\n'
         "    cout<<'}';\n"
         '   }\n   cout<<"],\\"xram_raw\\":{\\"463C\\":"<<r(0x463c)<<",\\"463D\\":"<<r(0x463d)\n'
         '       <<",\\"463F\\":"<<r(0x463f)<<",\\"4644\\":"<<r(0x4644)<<"}}\\n"<<flush;')
    edit('motronic405-adc-live-v1','motronic405-vm-mux-live-v1')
    edit('   }else if(op=="STEP"){','   }else if(op=="STEP"||op=="MUXSTEP"){')
    edit('      if(sensor.q.size()>=16','      if(op=="MUXSTEP")b+=8;\n      if(sensor.q.size()>=16')
    return src

def load(p):
    with p.open(newline='') as f:
        return list(csv.DictReader(f,delimiter=';'))
def paired_mux_access(d,final_raw):
    conv=load(d/'adc_conversions.csv')
    select=load(d/'mux_select.csv')
    pub=load(d/'mux_publications.csv')
    consume=load(d/'temperature_consumers.csv')
    requests=load(d/'adc_requests.csv')
    seeds=[840,852]
    for slot, id in enumerate((4,5)):
        event=[r for r in requests if int(r['id'])==id]
        assert [r['event'] for r in event]==['QUEUED','APPLIED','FIRST_ADC_SAMPLE'],event
        assert all(int(r['channel'])==slot+8 and int(r['requested_raw'])==final_raw[slot] for r in event)
        applied, first=(int(r['actual_cycle']) for r in event[1:])
        written=[r for r in conv if r['pc']=='dabe' and (int(r['command'])&7)==7 and int(r['selector'])==slot]
        assert written and all(int(r['raw10'])==(seeds[slot] if int(r['cycle'])<applied else final_raw[slot]) for r in written)
        assert first==next(int(r['cycle']) for r in written if int(r['cycle'])>=applied)
        first_publish=next(r for r in pub if r['address']==f'{0x463c+slot:x}' and int(r['cycle'])>first)
        assert first_publish['pc']=='dae4' and int(first_publish['selector'])==slot
        assert int(first_publish['stored_raw8'])==int(first_publish['packed_hi'])==final_raw[slot]>>2
        assert any(r['pc']=='da7a' and r['address']==f'{0x6080+256*slot:x}' and r['value']=='0' for r in select)
        # Check complete final intervals, not just one favorable sample.
        for r in pub:
            if r['address']==f'{0x463c+slot:x}' and int(r['cycle'])>=int(first_publish['cycle']):
                assert int(r['stored_raw8'])==int(r['packed_hi'])==final_raw[slot]>>2
        seen=[r for r in consume if r['pc']==['90df','913e'][slot] and int(r['cycle'])>int(first_publish['cycle'])]
        assert seen and all(int(r['raw'])==final_raw[slot]>>2 for r in seen),seen[:2]
        print(d.name,'slot',slot,'applied',applied,'sampled',first,'published',first_publish['cycle'],
              'raw10',final_raw[slot],'raw8',first_publish['stored_raw8'],'reader count',len(seen))
    # Collateral fields: ADC0/2/3/5/6 are host-identical inputs; verify actual conversions, and
    # extra external MUX6 is independent of the two changed slots and of direct ADC7.
    for ch,value in {0:400,2:333,3:444,5:666,6:777}.items():
        results=[int(r['raw10']) for r in conv if int(r['command'])&7==ch and int(r['cycle'])>AT]
        assert results and set(results)=={value},(d,ch,results[:10])
    other=[r for r in pub if r['address']=='4644' and int(r['cycle'])>AT]
    assert other and all(int(r['stored_raw8'])==int(r['packed_hi'])==(912>>2) for r in other)
    return len(conv),len(pub),len(consume)

def demo(exe,rom,mask,tape,out):
    # Each variant queues both slots once at identical schedule; only one value changes.
    for name,raw in [('control',(840,852)),('mux0',(641,852)),('mux1',(840,701))]:
        d=out/name; d.mkdir()
        cmds=[
            'STATUS 1','RUN 2 17000000','MUXSTEP 3 18000000 8 641',
            f'MUXSTEP 4 18000000 0 {raw[0]}',f'MUXSTEP 5 18000000 1 {raw[1]}',
            'MUXSTEP 6 18000000 1 999','MUXSTEP 7 18000000 0 1024',
            'RUN 8 19500000','RUN 9 36000000','FINISH 10'
        ]
        p=subprocess.run([str(exe),str(rom),str(mask),str(tape),str(d),str(H)],
                         input='\n'.join(cmds)+'\n',encoding='ascii',capture_output=True,timeout=40)
        (d/'requests.log').write_text('\n'.join(cmds)+'\n')
        (d/'receipts.jsonl').write_text(p.stdout)
        (d/'worker.log').write_text(p.stderr)
        assert p.returncode==0,(name,p.returncode,p.stderr,p.stdout[-1800:])
        reports=list(map(json.loads,p.stdout.splitlines()))
        assert reports[0]=={'status':'READY','protocol':'motronic405-vm-mux-live-v1','model_cycle':0,'horizon':H}
        expected=['STATUS','REACHED','RANGE_REJECTED','QUEUED','QUEUED','SLOT_CONFLICT','RANGE_REJECTED','REACHED','REACHED','SEALED_STOCK']
        assert [(x['id'],x['status']) for x in reports[1:]]==list(enumerate(expected,1))
        assert all(x['mux_model'] for x in reports[1:])
        for q in reports[-3:]:
            assert q['applied']==q['sampled']==2 and q['superseded']==q['pending']==0
            assert [(q['mux'][i]['external_raw10'],q['mux'][i]['sample_raw10']) for i in (0,1)]==[(n,n) for n in raw]
            assert q['xram_raw']=={'463C':raw[0]>>2,'463D':raw[1]>>2,'463F':333>>2,'4644':912>>2}
            assert q['adc'][2]['external_raw10']==q['adc'][2]['sample_raw10']==333
            assert q['adc'][7]['external_raw10']==888  # Not mislabeled IAT/ECT.
        counts=paired_mux_access(d,raw)
        summary=(d/'summary.txt').read_text()
        assert 'status=complete' in summary and 'ROM_check=PASS' in summary
        assert all(k+'=0' in summary for k in ['resets','watchdog','HSI_lost','HSO_overwrite','overruns','collisions'])
        print(name,'rows ADC/publish/consumer',counts,summary.strip())

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--base',type=Path,default=Path('live_bench_package_1744'))
    p.add_argument('--tape',type=Path,default=Path('virtual_bench_1733/base/scenario.csv'))
    p.add_argument('--rom',type=Path,default=Path('stock25/b25/7951.bin'))
    p.add_argument('--mask',type=Path,default=Path('temp_audit/mask.bin'))
    p.add_argument('--out',type=Path,required=True)
    a=p.parse_args()
    base,tape,rom,mask,out=[getattr(a,x).resolve() for x in ['base','tape','rom','mask','out']]
    inputs={k:base/k for k in ('live.cpp','core58.inc','board.inc')}|{'tape':tape,'rom':rom,'mask':mask}
    assert {k:sha(v) for k,v in inputs.items()}==PINS,'mismatched pinned input'
    rb=rom.read_bytes()
    for pc,hexbytes in [(0xdae4,'c64403'),(0x90df,'b3013c4627'),(0x913e,'b3013d4627'),(0x913b,'c4d049'),(0x91aa,'c4d449')]:
        raw=bytes.fromhex(hexbytes);assert rb[pc-0x8000:pc-0x8000+len(raw)]==raw,hex(pc)
    src=build(inputs['live.cpp'].read_text())
    out.mkdir(exist_ok=False)
    f=out/'mux_live.cpp';f.write_text(src)
    exe=out/'mux_live'
    subprocess.run(['g++','-O2','-std=c++17','-fwrapv','-I'+str(base),str(f),'-o',str(exe)],check=True)
    demo(exe,rom,mask,tape,out)
    print('PASS: independent runtime channel proof, pinned source SHA',sha(f))

if __name__=='__main__':
    main()


