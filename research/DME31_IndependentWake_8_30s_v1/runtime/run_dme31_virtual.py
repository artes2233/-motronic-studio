#!/usr/bin/env python3
"""Bounded Bosch 405 virtual DME31-normal STATUS_L_SONDE acceptance. No hardware."""
from __future__ import annotations
import argparse,csv,hashlib,io,json,os,re,resource,secrets,struct,subprocess,tempfile,zipfile
from collections import Counter
from pathlib import Path,PurePosixPath

P05='b6b7bc506bdf5d8404d2af31d0dd161e6d9e75557f27667f23200bdb5588ad80'
CORE='677764b9568f6fba9cd00bd2acfce585ea232411d70e4f714c6082d4395bd856'
ROM='57302f5be00760fae50a1a4e033a19ba7206b0709201f44d5e21f086f4536822'
MASK='5923ed1baf97bf52dcd9b01f62e9414239412af846ad310ae63c539a473e61b8'
PRG='e92eeb2b994374e2b6621f5ae73211724488f38ccac21206eea9a2353e5ee47b'
CASELIST=(('A1_777',777,'complete'),('A2_777',777,'complete'),('B1_650',650,'complete'),
          ('B2_800',800,'complete'),('N1_400_in_session',400,'incomplete'),('N2_400_at_boot',400,'no_handshake'))
DATAFILES=('wire.csv','client.csv','serial.csv','lattice.csv','snapshot_read.csv','adc_native.csv','adc_conversions.csv','summary.txt')
CHANGE=19_125_000  # Native model legacy tick; same prerecorded wake, after identification and before the query.
CHILD={'LC_ALL':'C','PATH':os.getenv('PATH',os.defpath)}
JOB='STATUS_L_SONDE'

def require(x,c):
    if not x: raise ValueError(c)
def sha(b):return hashlib.sha256(b).hexdigest()
def data(p,max_bytes):
    require(p.is_file() and 0<p.stat().st_size<=max_bytes,'UNAVAILABLE_OR_OUT_OF_BOUNDS: '+p.name)
    return p.read_bytes()
def pin(p,expected,lim):
    b=data(p,lim);require(sha(b)==expected,'INPUT_SHA: '+p.name);return b
def packjson(obj):
    return (json.dumps(obj,ensure_ascii=False,indent=2)+'\n').encode('utf-8')
def rows(p,sep=';'):
    b=p.read_bytes()
    require(len(b)<500_000,'NATIVE_CSV_LIMIT')
    return list(csv.DictReader(io.StringIO(b.decode('ascii')),delimiter=sep))
def hexval(s):
    require(bool(re.fullmatch(r'[0-9A-Fa-f]{1,2}',s)),'OCTET')
    return int(s,16)
def inv(bs):return bytes(x^255 for x in bs)
def replacement(b,a,c):
    require(b.count(a)==1,'UNIQUE_PINNED_HOST_EDIT');return b.replace(a,c)

def load_job(d):
    """Inspect the pinned reconstructed PRG as data; never execute EDIABAS bytecode."""
    u=lambda a,i:struct.unpack_from('<I',a,i)[0]
    dec=d[:160]+bytes(x^247 for x in d[160:])
    j=u(d,0x88); count=u(d,j)
    require(count==34,'NORMAL_DME31_JOB_DIRECTORY')
    items={}
    for i in range(j+4,j+4+68*count,68):
        key=dec[i:i+64].split(b'\0',1)[0].decode('ascii')
        require(key not in items,'PRG_DUPLICATE_JOB')
        items[key]=(i,u(dec,i+64))
    require(items.get(JOB)==(0x9B6C,0x62D5),'PRG_JOB')
    j=u(d,0x84);tables=u(dec,j);found=[]
    for i in range(j+4,j+4+80*tables,80):
        if dec[i:i+64].split(b'\0',1)[0]==b'BETRIEBSWMATRIX':
            found.append((i,struct.unpack_from('<4I',dec,i+64)))
    require(found==[(0x13061,(0x9f28,0,8,10))],'PRG_MATRIX')
    p=found[0][1][0]
    fields=[]
    for _ in range(11):
        q=p; parts=[]
        for _ in range(8):
            end=dec.index(0,p)
            parts.append(dec[p:end].decode('ascii'));p=end+1
        if parts[0]=='L_Sonde':
            fields.append((q,parts))
    require(fields==[(0xA063,['L_Sonde','ADC','0x06','HL','1','0.00125','0','V'])],'PRG_NAMED_ADC_FORMAT')
    return {'job':JOB,'parameter':'L_Sonde','selector':int(fields[0][1][2],16),'encoding':'RAW10_UNSIGNED_BE',
            'display_scale':'DIOLUM × 0.00125 V ONLY, NOT PHYSICAL VOLTAGE'}

def assemble(p05_bytes,tmp,j):
    with zipfile.ZipFile(io.BytesIO(p05_bytes)) as z:
        require(len(z.namelist())==len(set(z.namelist()))==22 and z.testzip() is None,'P05_ARCHIVE_CRC')
        m=dict((n,h) for h,n in (r.split(maxsplit=1) for r in z.read('SHA256SUMS.txt').decode().splitlines() if r.strip()))
        require(len(m)==21 and all(sha(z.read(n))==h for n,h in m.items()),'P05_MEMBER_SHA')
        stock={n:z.read(n) for n in m if n.startswith('src/')}
        require(set(stock)=={'src/main.cpp','src/core58.inc','src/board.inc','src/tests.inc','src/timing.inc','src/online.inc','src/group_observe.inc'},'P05_SOURCE_SET')
        require(sha(stock['src/core58.inc'])==CORE,'P05_BH_CPU_BASE')
        tape=z.read('passive.csv')
    if j['selector']!=6: raise ValueError('STATIC_NAMED_JOB_ALLOWLIST')
    old=stock['src/main.cpp'];new=old
    # The only application action is changed in the virtual tester (never in the VM ROM or CPU core).
    new=replacement(new,b'plan.push_back({1,2,0xfe,6,0x0842});',
                    ('plan.push_back({8,%d,0xfb,6,0});'%j['selector']).encode('ascii'))
    # Do not produce the historic worker's full model-memory or generic UART dump files.
    new=replacement(new,b',uart(dir/"uart.bin",ios::binary),snapshot(dir/"memory.bin",ios::binary)',b'')
    new=replacement(new,b'if(!bus||!log||!summary||!uart||!coverage||!snapshot)',b'if(!bus||!log||!summary||!coverage)')
    new=replacement(new,b'if(!c.output.empty())uart.write((char*)c.output.data(),c.output.size());',b'')
    new=replacement(new,b'snapshot.write((char*)c.mem.data(),65536);',b'')
    new=replacement(new,b'||!uart.flush()||!snapshot.flush()',b'')
    stock['src/main.cpp']=new
    for n,b in stock.items():
        f=tmp/n;f.parent.mkdir(parents=True,exist_ok=True);f.write_bytes(b)
    exe=tmp/'run_virtual'
    subprocess.run(['g++','-O2','-std=c++17','-fwrapv',str(tmp/'src/main.cpp'),'-o',str(exe)],check=True,env=CHILD,cwd=tmp,timeout=35,capture_output=True)
    return tape,exe,{'base_main_cpp_sha256':sha(old),'wrapper_main_cpp_sha256':sha(new),
                     'core_sha256':CORE,'board_sha256':sha(stock['src/board.inc']),'worker_build_sha256':sha(exe.read_bytes()),
                     'change_scope':['ONE_FIXED_NAMED_DIAGNOSTIC_JOB_IN_HOST_TESTER','REMOVE_DUMP_FILES_ONLY']}

def make_tape(base,v,kind):
    text=base.decode('ascii').splitlines()
    inis=[i for i,z in enumerate(text) if z=='0;ADC;6;777']
    require(len(inis)==1 and all(z.split(';')[1] in ('HSI','P23','BOARD','ADC','BUS') for z in text),'P05_PASSIVE_START')
    if kind=='no_handshake':
        text[inis[0]]=f'0;ADC;6;{v}'
    else:
        i=next(i for i,z in enumerate(text) if int(z.split(';')[0])>CHANGE)
        text.insert(i,f'{CHANGE};ADC;6;{v}')
    return ('\n'.join(text)+'\n').encode('ascii')

def limits():
    resource.setrlimit(resource.RLIMIT_CPU,(11,11))
    resource.setrlimit(resource.RLIMIT_AS,(768*1024*1024,768*1024*1024))
    resource.setrlimit(resource.RLIMIT_FSIZE,(8*1024*1024,8*1024*1024))

def acquire(tmp,out,exe,rom,mask,t,role):
    output=tmp/role
    rr=subprocess.run([str(exe),str(rom),str(mask),str(t),str(output),'3000000','0','0','43'],
                      check=True,capture_output=True,env=CHILD,cwd=tmp,timeout=18,preexec_fn=limits)
    require(rr.stdout==(output/'summary.txt').read_bytes(),'SAME_WORKER_STDOUT_AND_SUMMARY')
    require(not (output/'memory.bin').exists() and not (output/'uart.bin').exists(),'NO_MODEL_DUMPS')
    dst=out/role;dst.mkdir()
    for n in DATAFILES:
        (dst/n).write_bytes(data(output/n,499_999) if n!='lattice.csv' or (output/n).stat().st_size else b'')
    (dst/'tester_status.log').write_bytes(rr.stderr)
    return dst

def verify(d,want,kind,receipt,tape_sha):
    """Verify new outputs independently of the C++ client, not fixture or serial-side output injection."""
    wire=rows(d/'wire.csv'); cl=rows(d/'client.csv'); ser=rows(d/'serial.csv')
    replyrows=rows(d/'snapshot_read.csv')
    conv=[r for r in rows(d/'adc_conversions.csv') if r['pc']=='2b83']
    selects=[r for r in rows(d/'adc_native.csv') if r['pc']=='2b83']
    x=(d/'summary.txt').read_text()
    require(all(z in x for z in ('wd=0','overruns=0','collisions=0','HSI_lost=0','software_resets=0','ROM_check=PASS')),'NATIVE_ERROR_OR_ECU_IDENTITY')
    T=[e for e in cl if e['event']=='TX'];R=[e for e in cl if e['event']=='RX'];stop=[e for e in cl if e['event']=='STOP']
    require(len(T)==len(R)==len(stop),'TESTER_BYTE_COUNTS')
    tx=bytes(hexval(r['data']) for r in T)
    require(tx==bytes(hexval(r['data']) for r in R) and all(s['data']=='0' and s['bit9']=='1' and s['stop']=='0' for s in stop),'TX_TO_NATIVE_RI_OR_STOP')
    E=bytes(int(r['decoded']) for r in wire)
    require(all(r['wire_result']=='OK' and r['sent']==r['decoded'] and r['idle_after_cut']=='1' for r in wire),'ECU_ADC_BYTES_ACTUALLY_DECODED')
    sent=[s for s in ser if s['addr']=='7']
    require(len(sent)==len(wire),'PHYSICAL_MODEL_UART_TX_COUNT')
    for sr,wr in zip(sent,wire):
        t=int(wr['start'])
        require(int(sr['cycle'])*3==t and hexval(sr['value'])==int(wr['sent']),'NATIVE_SBUF_WRITE')
        require(int(wr['sample_stop'])==t+23750,'MODEL_RX_STOP_TIME')
    with (d/'lattice.csv').open() as f: lat=list(csv.reader(f))
    RI=[list(map(int,r[1:])) for r in lat if r[0]=='RI'];TI=[list(map(int,r[1:])) for r in lat if r[0]=='TI']
    samples=[list(map(int,r[1:])) for r in lat if r[0]=='sample']
    require(len(RI)==len(T) and len(TI)==len(wire) and len(samples)==11*len(T),'MODEL_SAMPLE_COUNTS')
    require(all(i==hexval(e['data']) and s==int(e['cycle']) and at==s+24320 and 0<=seen-at<6 and v&64 and flags&64
                for e,(s,i,at,seen,v,flags) in zip(T,RI)),'ACTUAL_GUEST_UART_RX')
    require(all([r[1] for r in samples[i*11:(i+1)*11]]==list(range(11)) and samples[i*11+10][4]==1 for i in range(len(T))),'ACTUAL_TESTER_MODEL_STOP_SAMPLES')
    require(all(s==int(w['start']) and i==int(w['sent']) and at==s+21760 and seen>=at and v&32 and flags&64
                for w,(s,i,at,seen,v,flags) in zip(wire,TI)),'ACTUAL_GUEST_UART_TX')
    out={'role':d.name,'private_session_id':receipt,'tape_sha256':tape_sha,'expected_virtual_ADC6_RAW10':want,
         'tester_TX_bytes':len(T),'ECU_TX_bytes':len(wire),'run_summary':x.splitlines()[0],
         'capture_sha256':{n:sha((d/n).read_bytes()) for n in (*DATAFILES,'tester_status.log')}}
    if kind=='no_handshake':
        require(not E and not tx and not conv and not selects and not replyrows and x.startswith('status=limit'),'BOOT_NEGATIVE_MUST_NOT_CLAIM_TRANSMISSION')
        return {**out,'status':'NO_GREETING_NO_QUERY_SENT'}
    require(E[:3]==bytes((0x55,0,0x81)),'MODELED_GREETING')
    identity=E[3:17]
    require(identity==bytes.fromhex('0d01f63530343030323136323003'),'STOCK_IDENTITY_REPLY')
    # One exact normal job only. The only expected sequences are the initial query and its response.
    req=bytes((4,2,8,6,3))
    pre=bytes((0x55,0,0x81))+identity+inv(req[:-1])
    require(E.startswith(pre),'MATCH_REQUEST_BYTE_BY_BYTE_AT_SBUF')
    block=E[len(pre):]
    require(tx==bytes((0x7e,))+inv(identity[:-1])+req+inv(block[:-1] if kind=='complete' else block),'MATCH_TESTER_BYTES_NOT_ARCHIVE_REPLAY')
    ident_tau=int(wire[16]['start'])+25000
    orig=int(T[14]['cycle'])
    require(ident_tau<3*CHANGE<orig,'SCHEDULED_VALUE_FOLLOWS_COMMON_IDENT')
    require(len(conv)==len(selects)==1 and conv[0]['cycle']==selects[0]['cycle'] and int(conv[0]['raw10'])==want and
            int(conv[0]['command'],16)&7==6 and int(selects[0]['value'],16)&7==6,'ACTUAL_STOCK_ADC6_SAMPLE')
    native_tick=int(conv[0]['cycle'])
    require(int(T[18]['cycle'])<3*native_tick<int(wire[len(pre)]['start']),'ACTUAL_CAUSAL_ORDER_QUERY_SAMPLE_HEADER')
    out.update({'identity_tau':ident_tau,'tester_first_query_tau':orig,'adc_sample_legacy_tick':native_tick,'scheduled_input_legacy_tick':CHANGE,
                'adc_observed_RAW10':want})
    if kind=='incomplete':
        require(len(block)==3 and block==bytes((5,3,0xfb)) and not replyrows and x.startswith('status=limit'),'ONLY_TRUNCATED_RESPONSE_HEADER')
        return {**out,'status':'INCOMPLETE_RESPONSE_NO_VALUE','decoded_RAW10':None,'first_missing':'REPLY_FIRST_PAYLOAD_OCTET'}
    require(len(block)==6 and block[:3]==bytes((5,3,0xfb)) and block[-1]==3,'COMPLETE_RESPONSE_SHAPE')
    value=int.from_bytes(block[3:5],'big')
    require(0<=value<=1023 and value==want and len(replyrows)==1 and x.startswith('status=client_done'),'RAW10_FROM_FRESH_WIRE')
    claim=replyrows[0]; end=int(claim['response_cycle']); decimal_v=f'{value//800}.{(value%800)*125:05d}'
    require(bytes(hexval(y) for y in claim['data_hex'].split())==block[3:5] and
            end==int(wire[-1]['start'])+25000 and claim['epoch']=='1' and claim['seq']=='3','EXACT_NAMED_SNAPSHOT_VS_NATIVE_WIRE')
    return {**out,'status':'PASS_NAMED_VIRTUAL_READ','last_reply_tau':end,'decoded_RAW10':value,
            'DIOLUM_display_V_NOT_PHYSICAL':decimal_v,'source':'FRESH_VIRTUAL_STOCK_B25','job':JOB}

def main():
    a=argparse.ArgumentParser(description=__doc__)
    for name in ('p05','prg','stock','mask','out'):a.add_argument('--'+name,type=Path,required=True)
    x=a.parse_args()
    prg,rom,mask,p05=(x.prg.resolve(), x.stock.resolve(), x.mask.resolve(), x.p05.resolve())
    original=pin(prg,PRG,150_000)
    require(len(pin(rom,ROM,32768))==32768 and len(pin(mask,MASK,8192))==8192,'STOCK_AND_MASK_LENGTH')
    p05_data=pin(p05,P05,500_000)
    job=load_job(original)
    new=x.out.resolve()
    new.mkdir(mode=0o700,exist_ok=False)
    nonce=secrets.token_hex(16);cases=[]
    with tempfile.TemporaryDirectory(prefix='motronic-read-status-') as path:
        tmp=Path(path)
        base,worker,build=assemble(p05_data,tmp,job)
        for role,val,kind in CASELIST:
            tape=make_tape(base,val,kind);t=tmp/(role+'.csv');t.write_bytes(tape)
            proofdir=acquire(tmp,new,worker,rom,mask,t,role)
            item=verify(proofdir,val,kind,sha((nonce+'\0'+role).encode()),sha(tape))
            (proofdir/'input_tape.csv').write_bytes(tape)
            cases.append(item)
    by={c['role']:c for c in cases}
    require(by['A1_777']['capture_sha256']==by['A2_777']['capture_sha256'],'DETERMINISTIC_A1_A2_RAW_BYTE_MATCH')
    prefix=lambda tag:(new/tag/'wire.csv').read_bytes().splitlines()[:18]
    require(len({tuple(prefix(c['role'])) for c in cases if c['status']!='NO_GREETING_NO_QUERY_SENT'})==1,'SAME_WIRE_THROUGH_IDENTIFICATION')
    require(all(sha(f.read_bytes())==h for f,h in ((rom,ROM),(mask,MASK),(prg,PRG),(p05,P05))),'INPUTS_UNCHANGED')
    result={'schema':'motronic405.dme31.named-stock-vm-test.v1','status':'PASS_VIRTUAL_NAMED_STATUS_THREE_VALUES',
            'physical_sessions':0,'graphical_browser':'NOT_RUN','windows':'NOT_RUN','physical_units':'UNKNOWN',
            'wake':'P05_SYNTHETIC_FIXED_PASSIVE_PRELUDE_ONLY_NO_PHYSICAL_ADS','actual_prg_execution':False,
            'vm_pins':{'rom_sha256':ROM,'mask_sha256':MASK,'prg_sha256':PRG,'p05_sha256':P05,
            'launcher_sha256':sha(Path(__file__).read_bytes()),**build},
            'job':job,'time_basis':{'electrical_scale':'MODEL_NOT_MEASURED','ecu_wire_time':'P05_TAU','native_adc_time':'P05_LEGACY_TICK','relation':'tau=3×legacy tick'},
            'base_tape_sha256':sha(base),'receipt_nonce':nonce,'runs':cases}
    (new/'receipt.json').write_bytes(packjson(result))
    with (new/'summary.csv').open('w',encoding='utf-8',newline='') as f:
        writer=csv.writer(f);writer.writerow(['source','role','job','input_ADC6_RAW10','status','ADC6_sample_legacy_tick','reply_tau','reply_RAW10','DIOLUM_display_V_NOT_PHYSICAL'])
        for u in cases:
            writer.writerow(['FRESH_VIRTUAL_STOCK',u['role'],JOB,u['expected_virtual_ADC6_RAW10'],u['status'],u.get('adc_sample_legacy_tick'),u.get('last_reply_tau'),u.get('decoded_RAW10'),u.get('DIOLUM_display_V_NOT_PHYSICAL')])
    print(json.dumps({'status':result['status'],'runs':[{k:c.get(k) for k in ('role','status','decoded_RAW10','tester_TX_bytes','ECU_TX_bytes')} for c in cases],
                      'receipt_sha256':sha((new/'receipt.json').read_bytes())},ensure_ascii=False))
if __name__=='__main__':main()
