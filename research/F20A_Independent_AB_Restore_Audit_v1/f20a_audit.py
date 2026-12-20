#!/usr/bin/env python3
"""Read-only evidence checks for one scoped Bosch 405 native F20A VM call."""
import argparse, collections, csv, hashlib, io, json, re, struct
from pathlib import Path

STOCK = '57302f5be00760fae50a1a4e033a19ba7206b0709201f44d5e21f086f4536822'
MASK = '5923ed1baf97bf52dcd9b01f62e9414239412af846ad310ae63c539a473e61b8'
SCENARIO = '06b506c39856141e0244eed6055dcc5a602d0f4a3c46fda816302ed952c4e973'
TAPE = 'aca734a2da6c0c5f12b56b9bf787ec0dc6c7c0c116a029734afc8ea21225cde2'
ROM_START, DESC, BASE, SLOT, MAP, BODY, END = (0x8000,0x823a,0xf8ce,0xf910,0xf20a,0xf21b,0xf245)
CELL, TARGET, OLD, NEW = 0xf22c,33,85,86
PROBE_PINS = {
 'map_calls.csv':'ed5f08f74343cf93277da9a29ac7b4fcd6f58ba30bfba26590f0fbc11ab8d31a',
 'map_reads.csv':'bf837158f9fa40880fd7d07e1f81b08b9d54bc38bac15d8f5810503d60bb95b4',
 'summary.txt':'f6f2132d8afe08b020b3c8374f41317d62fa984bde8740a31a721be7aacb9aeb',
}
class Rejected(ValueError):pass
def require(ok,msg):
    if not ok:raise Rejected(msg)
def sha(b):
    return hashlib.sha256(b).hexdigest()
def pin(p,s):
    d=p.read_bytes()
    require(sha(d)==s,'FILE_DIGEST:'+p.name)
    return d
def u16(d,addr):
    return struct.unpack_from('<H',d,addr-ROM_START)[0]
def b(d,addr):
    return d[addr-ROM_START]
def number(x):
    require(type(x) is str and re.fullmatch('0|[1-9][0-9]*',x) is not None,'DECIMAL')
    return int(x)
def address(x):
    require(type(x) is str and re.fullmatch('[0-9a-f]+',x) is not None and len(x)<=4,'HEX')
    return int(x,16)
def parser(d,head):
    p=csv.DictReader(io.StringIO(d.decode('ascii')),delimiter=';')
    require(p.fieldnames==head.split(';'),'HEADER:'+head)
    out=list(p)
    require(all(None not in r and all(v is not None for v in r.values()) for r in out),'ROW_WIDTH')
    return out
def scenarios(path):
    s=pin(path/'scenario.json',SCENARIO)
    tape=pin(path/'input_tape.csv',TAPE)
    cfg=json.loads(s)
    rpm,end=cfg['rpm_nominal'],cfg['duration_model_cycles']
    require(rpm==1800 and end==8164539 and cfg['phase_enabled'] is True,'PREDEFINED_SCENARIO')
    edges=[(0,'BOARD',0,32),(0,'P23',0,1)]
    edges+= [(0,'ADC',i,v) for i,v in enumerate(cfg['adc_raw10'])]
    edges+= [(x['cycle'],'ADC',x['adc_channel'],x['raw10']) for x in cfg['steps']]
    def stamp(k):return 120000+(2*k*4000000+rpm)//(2*rpm)
    g=0
    while stamp(g*120+1)<end:
        for i in range(1,117):
            tick=stamp(g*120+i)
            if tick>=end:break
            edges.append((tick,'HSI',1,i%2))
        if g%2:
            t=stamp(g*120+3)
            if t<end:edges.append((t,'P23',0,0))
            if t+5000<end:edges.append((t+5000,'P23',0,1))
        g+=1
    order={'BOARD':0,'ADC':1,'HSI':2,'P23':3}
    edges.sort(key=lambda x:(x[0],order[x[1]],x[2]))
    edges[1:10]=sorted(edges[1:10],key=lambda x:x[1]!='P23')
    require((''.join(';'.join(map(str,x))+'\n' for x in edges)).encode()==tape,'RENDERED_TAPE_BYTES')
    return len(edges),end

def stock_map(rom):
    require(sha(rom)==STOCK and len(rom)==32768,'ROM_IDENTITY')
    desc=u16(rom,DESC)
    require(desc==0x2042 and BASE+(desc&0x1ffe)==SLOT and u16(rom,SLOT)==MAP,'DESCRIPTOR_SLOT')
    require(b(rom,MAP)==0xcd and b(rom,MAP+1)==6 and b(rom,0xf212)==0xcb and b(rom,0xf213)==7,'RAW_HEADER')
    axisd=lambda a,n:tuple(b(rom,a+2+i) for i in range(n))
    y,x=axisd(MAP,6),axisd(0xf212,7)
    by,bx=tuple(256-sum(y[i:]) for i in range(6)),tuple(256-sum(x[i:]) for i in range(7))
    require(by==(20,30,45,65,90,125) and bx==(0,8,16,32,64,96,160),'RAW_AXES')
    require(BODY+6*7==END and b(rom,CELL)==OLD,'F20A_BODY')
    return by,bx
def div0(n,d):
    return (abs(n)//d)*(-1 if n<0 else 1)
def bracket(a,v):
    for i in range(len(a)-1):
        if a[i]<=v<a[i+1]:return i,v-a[i],a[i+1]-a[i]
    raise Rejected('OBSERVED_MIDSPAN_ONLY')
def cell(ar,ac):
    return BODY+ar*7+ac
def oracle(rom,axes,cd,cb,edit=False):
    y,x=axes
    iy,dy,sy=bracket(y,cd)
    ix,dx,sx=bracket(x,cb)
    def rd(a):
        return NEW if edit and a==CELL else b(rom,a)
    def row(i):
        z,w=rd(cell(i,ix))*256,rd(cell(i,ix+1))*256
        return z+div0((w-z)*dx,sx)
    low,high=row(iy),row(iy+1)
    return low+div0((high-low)*dy,sy)
def expected_transcript(axes,cd,cb):
    y,x=axes;iy,*_=bracket(y,cd);ix,*_=bracket(x,cb)
    result=[(0x3640,DESC),(0x3640,DESC+1),(0x3657,SLOT),(0x3657,SLOT+1)]
    for a,k,n in [(0xf20a,iy,len(y)),(0xf212,ix,len(x))]:
        result += [(0x36a6,a),(0x36ae,a+1)]
        result += [(0x36bc,a+2+z) for z in range(n-1,k-1,-1)]
        result += [(0x36d7,a+2+k)]
    for i in (iy,iy+1):
        a=cell(i,ix)
        result += [(0x36fc,a+1),(0x3703,a),(0x3722,a)]
    return result

CALLHEAD='tick;step;call_id;phase;pc;next;cd;cb;r27;r1a;rw6e;q8_8;ram4663;ram44cc;r68;divisor;w4472;b465b;flag4006'
READHEAD='seq;tick;step;call_id;pc;cpu_addr;raw'
TRANSHEAD='tick;step;call_id;phase;pc;cpu_addr;before;after;rom_delta_bytes'
PHASES=[('ENTER',0xc312,0xc316),('STORE_4663',0xc319,0xc31e),('STORE_44CC',0xc356,0xc35b)]

def check_rows(calls,reads,rom,axes,edit=False):
    groups=collections.defaultdict(list)
    rgroup=collections.defaultdict(list)
    for o in calls:groups[number(o['call_id'])].append(o)
    prev=(0,0)
    for i,v in enumerate(reads,1):
        u=(number(v['tick']),number(v['step']))
        require(number(v['seq'])==i and u>=prev,'READ_SEQ_OR_TICK')
        prev=u
        rgroup[number(v['call_id'])].append(v)
    require(set(groups)==set(rgroup)==set(range(1,len(groups)+1)) and TARGET in groups,'CALL_COVERAGE')
    evidence={}
    last=-1
    observed=collections.Counter()
    for k,c in groups.items():
        want=edit and k==TARGET
        require([(v['phase'],address(v['pc']),address(v['next'])) for v in c]==PHASES,'NATIVE_CONSUMER_PC')
        ts=[number(o['tick']) for o in c]; ss=[number(o['step']) for o in c]
        require(last<ts[0]<ts[1]<ts[2] and ss[0]<ss[1]<ss[2],'CALL_TIME_OR_STEP')
        last=ts[2]
        cd,cb=number(c[0]['cd']),number(c[0]['cb'])
        g=rgroup[k]
        require(cd in (44,45) and cb==35 and all(number(r['cd'])==cd and number(r['cb'])==cb and
            number(r['r27'])&1==0 and number(r['rw6e'])==BASE for r in c) and number(c[0]['r1a'])==DESC,
            'GATE_OR_OPERANDS')
        require([(address(x['pc']),address(x['cpu_addr'])) for x in g]==expected_transcript(axes,cd,cb),'WRONG_CELL_OR_OPERAND_PC')
        for v in g:
            addr=address(v['cpu_addr']);raw=number(v['raw'])
            current=NEW if want and addr==CELL else b(rom,addr)
            require(ts[0]<number(v['tick'])<ts[1] and ss[0]<=number(v['step'])<ss[1] and 0<=raw<=255,'SOURCE_READ_TIMING_DOMAIN')
            require(current==raw,'ROM_OPERAND_BYTE')
        result=oracle(rom,axes,cd,cb,want)
        require(number(c[1]['q8_8'])==result and number(c[1]['ram4663'])==result//256,'LUT_RESULT_OR_CONSUMER')
        require(number(c[2]['q8_8'])==result and number(c[2]['ram4663'])==result//256,'LUT_POST_CONSUMER_STATE')
        observed[cd,cb,result]+=1
        if k==TARGET:
            require((cd,cb)==(45,35),'TARGET_NATIVE_CONTEXT')
            evidence={'call':k,'inputs_raw':[cd,cb],'enter_tick':ts[0],'store4663_tick':ts[1],
                      'store44cc_tick':ts[2],'q8_8':result,'raw4663':result//256,
                      'raw44cc':number(c[2]['ram44cc']),
                      'target_reads':[{'seq':number(v['seq']),'tick':number(v['tick']),'pc':v['pc'],'byte':number(v['raw'])}
                         for v in g if address(v['cpu_addr'])==CELL]}
    return {'calls':len(groups),'data_read_witnesses':len(reads),'target':evidence,
            'observed_by_input':[[*k,v] for k,v in sorted(observed.items())]}

def diff_guard(rom,other):
    require(len(rom)==len(other)==32768,'PATCH_SIZE')
    require([(i+ROM_START,x,y) for i,(x,y) in enumerate(zip(rom,other)) if x!=y]==[(CELL,OLD,NEW)],'NOT_SINGLE_DESIGNATED_BYTE')

def bad_checks(rom,axes,calls,reads):
    import copy
    def reject(fn, expect):
        try:fn()
        except Rejected as e:
            require(str(e)==expect,'WRONG_REJECTION '+str(e))
            return str(e)
        raise Rejected('INVALID_CLAIM_ACCEPTED')
    alias=copy.deepcopy(reads)
    r,=[r for r in alias if r['call_id']==str(TARGET) and r['pc']=='36fc' and r['cpu_addr']=='f22d']
    require(b(rom,0xf226)==number(r['raw'])==114,'ALIAS_CONTRAST')
    r['cpu_addr']='f226'
    r2=copy.deepcopy(reads)
    x,=[r for r in r2 if r['call_id']==str(TARGET) and r['cpu_addr']=='823b']
    x['raw']=str(number(x['raw'])^1)
    # In-memory comparison only, never return or write a modified ROM image.
    one=bytearray(rom);one[CELL-ROM_START]=NEW
    diff_guard(rom,one)
    two=bytearray(one);two[0xf22d-ROM_START]^=1
    altered_claim=copy.deepcopy(calls)
    x,=[r for r in altered_claim if r['call_id']==str(TARGET) and r['phase']=='STORE_4663']
    x['q8_8']='22688';x['ram4663']='88'
    return {'same_raw_wrong_cell':reject(lambda:check_rows(calls,alias,rom,axes),'WRONG_CELL_OR_OPERAND_PC'),
            'changed_high_descriptor_byte':reject(lambda:check_rows(calls,r2,rom,axes),'ROM_OPERAND_BYTE'),
            'second_changed_binary_byte':reject(lambda:diff_guard(rom,two),'NOT_SINGLE_DESIGNATED_BYTE'),
            'replayed_A_operand_data_with_new_B_claim':reject(lambda:check_rows(altered_claim,reads,rom,axes,True),'ROM_OPERAND_BYTE')}

def metrics(path,n,end):
    d=dict(x.split('=',1) for x in (path/'summary.txt').read_text().strip().split())
    require(d['status']=='complete' and all(d[k]=='0' for k in ('resets','watchdog','HSI_lost','HSO_overwrite','overruns','collisions')) and
            d['events']==f'{n}/{n}' and d['offline_no_uart_client']=='1' and d['ROM_check']=='PASS','WORKER_STATUS')
    require(n==3542 and end<=number(d['model_cycles'])<=end+128,'WORKER_TERMINAL')
    tr=(path/'trace.csv').read_text().splitlines()
    header=tr[0].split(';')
    final=dict(zip(header,tr[-1].split(';')))
    require(final['step']==d['steps'] and final['cycles']==d['model_cycles'],'TRACE_END')
    return {'input_rows':n,'terminal_tick':number(d['model_cycles']),'steps':number(d['steps']),
            'trace_rows':len(tr)-1,'original_check_on_worker_exit':d['ROM_check']}

def loadrows(d):
    head=CALLHEAD if d.name=='probe' else CALLHEAD.replace('divisor','w68_plus_0x16')
    return parser((d/'map_calls.csv').read_bytes(),head), parser((d/'map_reads.csv').read_bytes(),READHEAD)
def probe(root,rom,axes,n,end):
    q=root/'probe'
    for name,d in PROBE_PINS.items():pin(q/name,d)
    c,r=loadrows(q)
    prior=check_rows(c,r,rom,axes)
    require(not parser((q/'vm_transactions.csv').read_bytes(),TRANSHEAD),'PROBE_HAS_EDITS')
    require(prior['calls']==98 and prior['data_read_witnesses']==2402,'KNOWN_PROBE_COVERAGE')
    return {'scope':'ARCHIVED_READONLY_NATIVE_PROBE_NOT_A_B_RESTORE',
        'run':metrics(q,n,end),'native':prior,'counterexamples':bad_checks(rom,axes,c,r),
        'hypothesis_only_at_probe_time':{'base_q8_8':oracle(rom,axes,45,35),
             'changed_q8_8':oracle(rom,axes,45,35,True),'target_cpu':hex(CELL)}}

IOHEAD='seq;tick;step;source_call_id;kind;pc;cpu_addr;raw'
WORKER='c8d428dca36c036c26e8546e168f307450a45bbf4de107d5c7f76c398a627cb4'
SOURCE_PINS = {
 'qual_gate.inc':'de42c6467f9240f5019cc92441f0b877334d7f50dc0bd87f4fa76f551749a6b8',
 'bench_bounded.cpp':'2529e14ff877f3f602a15404bafcc2bd850b5034a45c57e8f3e1df03a7612d03',
 'core58.inc':'1174ac2f29f113d2e65ff1b30b896b9ad4015e7d250953cca2a4c1ca3448b7c7',
}
def check_transactions(d,qual,obs):
    xs=parser((d/'vm_transactions.csv').read_bytes(),TRANSHEAD)
    if not qual:
        require(xs==[],'CONTROL_TRANSACTIONS')
        return []
    require(len(xs)==2,'APPLY_RESTORE_COUNT')
    tx0,tx1=xs
    require([(x['phase'],address(x['pc']),address(x['cpu_addr']),number(x['before']),number(x['after']),number(x['rom_delta_bytes'])) for x in xs]==
            [('APPLY_PRIVATE_VM',0xc316,CELL,OLD,NEW,1),('RESTORE_PRIVATE_VM',0xc31e,CELL,NEW,OLD,0)],
            'ONE_BYTE_APPLY_RESTORE_RECEIPT')
    require(all(number(x['call_id'])==TARGET for x in xs) and number(tx0['tick'])==obs['enter_tick'] and
            number(tx0['step'])==220506 and number(tx1['step'])==220622 and
            obs['enter_tick']<obs['target_reads'][0]['tick']<obs['target_reads'][1]['tick']<obs['store4663_tick']<number(tx1['tick'])<obs['store44cc_tick'],
            'TRANSACTION_BOUNDARY_OR_READ_TIMING')
    return [{k:(v if k in ('phase','pc','cpu_addr') else number(v)) for k,v in x.items()} for x in xs]

def io_witness(d,calls,rom,expected):
    g=parser((d/'fallback_io.csv').read_bytes(),IOHEAD)
    last=(-1,-1)
    for i,r in enumerate(g,1):
        pair=(number(r['tick']),number(r['step']))
        require(i==number(r['seq']) and pair>=last,'FALLBACK_IO_TIME_OR_ROWS')
        last=pair
    hit=[r for r in g if number(r['source_call_id'])==TARGET]
    spec=[('r',0xc34a,0xea16),('r',0xc34a,0xea17),('w',0xc356,0x44cc),('w',0xc356,0x44cd),('r',0xe0b6,0x44cc),('r',0xe0b6,0x44cd)]
    require([(r['kind'],address(r['pc']),address(r['cpu_addr'])) for r in hit]==spec,'44CC_ACTUAL_IO_PCS')
    vals=[number(r['raw']) for r in hit]
    ticks=[number(r['tick']) for r in hit]
    seqs=[number(r['seq']) for r in hit]
    require(ticks[0]==ticks[1]<ticks[2]==ticks[3]<ticks[4]==ticks[5] and all(seqs[i]+1==seqs[i+1] for i in (0,2,4)) and all(0<=v<=255 for v in vals),
            'PAIRED_BYTE_IO')
    require(not any(q['kind']=='w' and address(q['cpu_addr']) in (0x44cc,0x44cd) for q in g[seqs[3]:seqs[4]-1]),'44CC_OVERWRITTEN_BEFORE_E0B6')
    div,store,read=map(lambda p:p[0]|(p[1]<<8),[vals[:2],vals[2:4],vals[4:]])
    st,=[r for r in calls if r['call_id']=='33' and r['phase']=='STORE_44CC']
    require(div==u16(rom,0xea16)==number(st['w68_plus_0x16'])==43478 and number(st['r68'])==0xea00,'DIVISOR_READ_ORIGIN')
    # Exact arithmetic for the witnessed C33E–C35B fragment; not general/physical.
    quotient=expected['raw4663']*25*number(st['w4472'])//div
    require(number(st['tick'])==ticks[2] and expected['store44cc_tick']==ticks[2] and
            expected['raw44cc']==store==read==quotient+number(st['b465b']),'DOWNSTREAM_VALUE_NOT_PREDICTED')
    # Tie the consumed 44CC to the downstream native publisher, still in RAW.
    ram=parser((d/'adc_ram_access.csv').read_bytes(),'seq;cycle;pc;kind;address_hex;value;aux')
    tail=[r for r in ram if r['pc']=='e0c1' and r['kind']=='w' and
          ticks[4]<number(r['cycle'])<=ticks[4]+64 and r['address_hex'] in ('8c','8d')]
    require([(v['address_hex'],number(v['value'])) for v in tail]==[('8c',read&255),('8d',read>>8)] and
            len(tail)==2 and number(tail[0]['seq'])+1==number(tail[1]['seq']) and
            tail[0]['cycle']==tail[1]['cycle'],'R8C_NATIVE_PUBLICATION')
    pair=[v for v in ram if v['pc']=='e0ae' and v['kind']=='w' and
          ticks[4]-64<=number(v['cycle'])<ticks[4] and v['address_hex'] in ('457c','457d')]
    require([(r['address_hex'],number(r['value'])) for r in pair]==[('457c',18),('457d',0)],'UNCHANGED_457C_CONTRAST')
    return {'separate_457C_lut_raw':18,'effective_R8C':read,'e0c1_tick':number(tail[0]['cycle']),
            'constant_cpu':'EA16','constant_value':div,'write44cc_tick':ticks[2],'read_e0b6_tick':ticks[4],
            'store44cc':store,'read44cc':read,'origin_call':TARGET,'intervening_writes':0,
            'formula':{'r49':expected['raw4663'],'speed_raw4472':number(st['w4472']),
                       'quotient':quotient,'add465b':number(st['b465b'])},'io_seq':seqs}

def files_sha(d):
    ls={p.name:sha(p.read_bytes()) for p in d.iterdir() if p.is_file()}
    require(len(ls)>10,'NATIVE_OUTPUT_SET')
    return ls

def actual(root,rom,axes,n,end):
    for name,d in SOURCE_PINS.items(): pin(root/'build_qualified'/name,d)
    pin(root/'map_qualified',WORKER)
    gate=(root/'build_qualified'/'qual_gate.inc').read_text()
    code=(root/'build_qualified'/'bench_bounded.cpp').read_text()
    require('changed_bytes(c,rom)==0&&c.mem[CELL]==OLD_RAW' in gate and
            'changed_bytes(c,rom)==1,"isolated one byte delta"' in gate and
            'changed_bytes(c,rom)==0,"restore stock byte"' in gate and
            'if(!equal(rom.begin(),rom.end(),c.mem.begin()+32768))' in code and
            '0xcf78' in code,'PRIVATE_COPY_GUARD_SOURCE')
    reports,hashes,cr,rr={},{},{},{}
    for name in ('A','B','B_repeat','Restock'):
        loc=root/name
        c,r=loadrows(loc)
        cr[name],rr[name]=c,r
        treated=name.startswith('B')
        data=check_rows(c,r,rom,axes,treated)
        require(data['calls']==98 and data['data_read_witnesses']==2402,'NATIVE_CALL_COVERAGE')
        reports[name]={'native':data,'transactions':check_transactions(loc,treated,data['target']),
                       'terminal':metrics(loc,n,end),'fallback_io':io_witness(loc,c,rom,data['target'])}
        hashes[name]=files_sha(loc)
    require(hashes['A']==hashes['Restock'] and hashes['B']==hashes['B_repeat'],'CONTROL_OR_TREATMENT_REPRODUCTION')
    baseline=files_sha(root/'baseline_passive')
    require(set(hashes['A'])-set(baseline)=={'map_calls.csv','map_reads.csv','fallback_io.csv','vm_transactions.csv'} and
            all(hashes['A'][k]==v for k,v in baseline.items()),'PASSIVE_OBSERVER_CHANGED_DATA')
    require(all(x==y for x,y in zip(cr['A'],cr['B']) if number(x['call_id'])<TARGET),'A_B_PRE_CONTEXT_MISMATCH')
    rkeys=['seq','call_id','pc','cpu_addr','raw']
    delta=[(a,b) for a,b in zip(rr['A'],rr['B']) if any(a[k]!=b[k] for k in rkeys)]
    require([(number(a['seq']),a['cpu_addr'],number(a['raw']),number(b['raw'])) for a,b in delta]==
            [(805,'f22c',OLD,NEW),(806,'f22c',OLD,NEW)] and all(a['tick']==b['tick'] and a['step']==b['step'] for a,b in delta),
            'CHANGED_INTERPOLATION_READS_NOT_EXACT')
    ea=reports['A']['native']['target'];eb=reports['B']['native']['target']
    require(ea['enter_tick']==eb['enter_tick'] and ea['inputs_raw']==eb['inputs_raw'] and
            (ea['q8_8'],eb['q8_8'],ea['raw4663'],eb['raw4663'],ea['raw44cc'],eb['raw44cc'])==
            (22456,22688,87,88,515,519),'SOURCE_TO_CONSUMER_EFFECT')
    return {'scope':'EXISTING_ACTUAL_NATIVE_B25_A_B_RESTOCK_READ_ONLY_AUDIT','input_tape_sha256':TAPE,
            'original_rom_sha256':STOCK,'original_mask_sha256':MASK,'worker_sha256':WORKER,
            'private_vm_single_byte_diff_receipts_confirmed':True,'new_vm_launched_by_this_auditor':False,
            'process_freshness_note':'Byte identity checks restoration and determinism, but read-back bytes alone cannot attest separate process starts.',
            'published_reports':reports,'passive_baseline_exact_files':len(baseline),
            'A_restored_exact_files':len(hashes['A']),'B_repeated_exact_files':len(hashes['B']),
            'changed_LUT_operand_reads_only':[(number(a['seq']),a['cpu_addr']) for a,b in delta],
            'restored_same_live_context_call35':{'raw_q8_8':22456,
                'validated':all(any(v['call_id']=='35' and v['phase']=='STORE_4663' and
                 (v['cd'],v['cb'],v['q8_8'],v['ram4663'])==('45','35','22456','87') for v in cr[k])
                 for k in ('A','B','Restock'))},
            'stored_raw_deltas':{'Q8_8':eb['q8_8']-ea['q8_8'],'4663':eb['raw4663']-ea['raw4663'],'44CC':eb['raw44cc']-ea['raw44cc']},
            'output_sha256':{'baseline_passive':baseline,**hashes}}


LAUNCH_RECORD='9204568603bb1e58bbbc695535e092b015aed0a793c8b5cfc244ee88317ecb0c'
PASSIVE='ccdd7761bd94b1a430c5d22aa7ac3ba4156a0273ab73e37d56ba2d9ebcef8416'
def launch_record(root,report,n,end):
    from datetime import datetime
    base=root/'launches'
    receipt=pin(base/'launch_receipts.json',LAUNCH_RECORD)
    r=json.loads(receipt)
    require(r['scope']=='LINUX_VM_ONLY_PROCESS_RECORD_NOT_SIGNATURE' and r['original_hashes_rechecked_after_all'] is True and
            r['input_tape_rows']==n and r['requested_model_cycles']==end and r['original_input_hashes']==
            {'rom':STOCK,'mask':MASK,'worker':WORKER,'scenario':SCENARIO,'input_tape':TAPE},'LAUNCHER_ORIGINAL_PROFILE')
    require([(o['label'],o['mode']) for o in r['runs']]==[
            ('A','read_only'),('B','one_cell'),('Restock','read_only'),('B_repeat','one_cell'),('baseline_passive','passive_reference')],
            'LAUNCHER_ROLE_ORDER')
    pids=set(); nonces=set(); prev=None; rows=[]
    for o in r['runs']:
        k=o['label'];d=base/k
        pid=o['pid_observed_by_launcher']; token=o['launcher_nonce']
        st=datetime.fromisoformat(o['start_utc']);et=datetime.fromisoformat(o['end_utc'])
        ns=o['elapsed_monotonic_ns']
        require(type(pid) is int and pid>0 and pid not in pids and isinstance(token,str)
                and re.fullmatch('[0-9a-f]{48}',token) and token not in nonces and
                o['exit']==0 and 0<ns<30_000_000_000 and st<et and (prev is None or prev<st),'LAUNCHER_DISTINCT_PROCESS')
        require(abs((et-st).total_seconds()-ns/1e9)<0.1,'WALL_TO_MONOTONIC_SANITY')
        pids.add(pid);nonces.add(token);prev=et
        raw=pin(base/(k+'.external_stdout.log'),o['stdout_sha256'])
        require(raw==(d/'summary.txt').read_bytes(),'EXTERNAL_STDOUT_BYTES')
        need_hashes=report['output_sha256'][k]
        require(set(need_hashes)==set(o['files'])=={p.name for p in d.iterdir() if p.is_file()},'LAUNCHER_OUTPUT_SET')
        for name,x in o['files'].items():
            b=(d/name).read_bytes()
            require(sha(b)==x['sha256']==need_hashes[name] and len(b)==x['bytes'],'LAUNCHER_OUTPUT_BYTESTREAM')
        require(o['worker_sha256']==(PASSIVE if k=='baseline_passive' else WORKER),'LAUNCHER_WORKER')
        rows.append({'label':k,'mode':o['mode'],'distinct_pid_and_nonce':True,'native_stdout_matches_summary':True,
                     'verified_files':len(o['files']),'exit':o['exit']})
    require(sum(x['verified_files'] for x in rows)==76,'LAUNCHER_ARTIFACT_COUNT')
    return {'receipt_sha256':LAUNCH_RECORD,'separate_processes':len(rows),'passed_output_files':76,
            'scope':'SEPARATE_TRUSTED_LAUNCHER_RECORD_NOT_A_SIGNATURE','experiments_are_reproductions':True,'runs':rows}

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('root',type=Path)
    p.add_argument('--rom',type=Path,required=True);p.add_argument('--mask',type=Path,required=True)
    p.add_argument('--actual',action='store_true')
    args=p.parse_args()
    rom=pin(args.rom,STOCK); m=pin(args.mask,MASK)
    require(len(m)==8192,'MASK_SIZE')
    axes=stock_map(rom)
    n,end=scenarios(args.root)
    result=actual(args.root,rom,axes,n,end) if args.actual else probe(args.root,rom,axes,n,end)
    if args.actual and (args.root/'launches'/'launch_receipts.json').is_file():
        result['external_launcher']=launch_record(args.root,result,n,end)
    print(json.dumps(result,sort_keys=True,indent=2))
if __name__=='__main__':main()
