"""Verify TPS01 outputs already captured from an immutable stock VM. No process, port or device I/O."""
import copy,csv,hashlib,json,sys
from pathlib import Path
from collections import Counter

ROM='57302f5be00760fae50a1a4e033a19ba7206b0709201f44d5e21f086f4536822'
MASK='5923ed1baf97bf52dcd9b01f62e9414239412af846ad310ae63c539a473e61b8'
BASE='a853bbc009441ececfaa60d29203856975aab851c87b483d0dcf7f4205e4b464'
MAP_SHA='a7da46581ea321fbfef2d10ba077256dd2ebbb73e7def034685acf61b0fd8f1c'
MAP_BYTES='cd060a0f14192383cb0708081020204060132e4e6d7b7c7d0e213d5f72747409172c5572757606101f446e7476040b15336f7a7e03080f256b8793'
STOCK_BYTES={0xc0a8:'af013f4620',0xc199:'b301074126',0xc19e:'58262022',0xc2b7:'c4cb22',
             0xc312:'a13a821a',0xc316:'ef2473',0xc319:'c701634649',0xc5cc:'c3015a451c',
             0x823a:'4220',0xf910:'0af2'}
ROLES=('control_A1','control_A2','adc2_B','adc3_negative','adc2_B_probe_off')
STREAMS=('adc_samples.csv','applied_adc.csv','cpu_access.csv','cpu_selected_steps.csv','native_signature.csv','receipt.txt')
def sha(b): return hashlib.sha256(b).hexdigest()
def must(v, why):
    if not v: raise ValueError(why)
def unique(v, tag):
    must(len(v)==1,(tag,len(v))); return v[0]
def iv(row,col): return int(row[col])
def tv(row): return iv(row,'tick_access')
def dec_trunc(n,d): return (-1 if n<0 else 1)*(abs(n)//d)
def map_q(map_bytes,cd,cb):
    # Stock two-axis delta-coded table. x=CB, y=CD; intermediate arithmetic truncates toward zero.
    y=tuple(256-sum(map_bytes[2+i:8]) for i in range(6))
    x=tuple(256-sum(map_bytes[10+i:17]) for i in range(7))
    must((y,x)==((20,30,45,65,90,125),(0,8,16,32,64,96,160)),'stock axes')
    grid=[map_bytes[17+i*7:24+i*7] for i in range(6)]
    def bracket(ax,v):
        return unique([i for i in range(len(ax)-1) if ax[i]<=v<ax[i+1]],'observed interpolation range')
    iy,ix=bracket(y,cd),bracket(x,cb)
    dx,sx=cb-x[ix],x[ix+1]-x[ix];dy,sy=cd-y[iy],y[iy+1]-y[iy]
    q=[]
    for line in (iy,iy+1):
        left,right=grid[line][ix:ix+2]
        q.append(left*256+dec_trunc((right-left)*256*dx,sx))
    value=q[0]+dec_trunc((q[1]-q[0])*dy,sy)
    return {'result_q8_8_raw':value,'cd_axis_raw':y,'cb_axis_raw':x,
            'selected_cells_0_based':[[i,j] for i in (iy,iy+1) for j in (ix,ix+1)],
            'cb_weight_num_den':[dx,sx],'cd_weight_num_den':[dy,sy]}
def verify(path,rom=None):
    mf_bytes=(path/'replay_manifest.json').read_bytes(); mf=json.loads(mf_bytes)
    must(mf['schema']=='motronic.tps01.passive_replay.v1' and mf['scope']=='FRESH_VIRTUAL_STOCK_B25_NO_PHYSICAL_IO','scope')
    must((mf['rom_sha256'],mf['mask_sha256'],mf['baseline_tape_archive_sha256'])==(ROM,MASK,BASE),'stock profile pins')
    must(set(mf['runs'])==set(ROLES),'known replay lanes')
    table=bytes.fromhex(MAP_BYTES); must(sha(table)==MAP_SHA,'exact table bytes')
    if rom:
        binary=rom.read_bytes()
        must(len(binary)==32768 and sha(binary)==ROM,'local stock ROM mismatch')
        must(binary[0x720a:0x7245]==table,'local F20A bytes mismatch')
        for pc,h in STOCK_BYTES.items():
            b=bytes.fromhex(h); must(binary[pc-0x8000:pc-0x8000+len(b)]==b,('stock instruction bytes',pc))
    files,csvs,tapes={}, {},{}
    for role in ROLES:
        lane=mf['runs'][role]; hashes=lane['native_outputs']
        must(set(hashes)==set(STREAMS),'known stream names')
        tape=(path/(role+'.tape.csv')).read_bytes()
        must(len(tape)<1000000 and sha(tape)==lane['tape_sha256'],'tape immutable')
        tapes[role]=[tuple(s.split(';')) for s in tape.decode('ascii').splitlines()]
        for f in STREAMS:
            data=(path/role/f).read_bytes()
            must(len(data)<3000000 and sha(data)==hashes[f],('source changed',role,f))
            files[role,f]=data
            if f.endswith('.csv'):
                rr=list(csv.DictReader(data.decode('ascii').splitlines(),delimiter=';'))
                must(len(rr)<=100000 and all(None not in x and None not in x.values() for x in rr),'CSV shape')
                csvs[role,f]=[{**x,'line':i,'_member':f,'_role':role} for i,x in enumerate(rr,2)]
        receipt=files[role,'receipt.txt'].decode('ascii').split()
        must(receipt[0]=='STOCK_ROM_MASK_BYTES_MATCH' and
             all(x in receipt for x in ('hsi_lost=0','resets=0','watchdog=0','outputs=0','overruns=0','collisions=0')),'terminal invariants')
        vals=dict(s.split('=',1) for s in receipt[1:])
        must(9600000<=int(vals['tick'])<=9600100,'terminal horizon')
        sample_acc=csvs[role,'adc_samples.csv']+csvs[role,'cpu_access.csv']
        z=sorted((iv(r,'seq'),iv(r,'tick_sample' if 'tick_sample'in r else 'tick_access')) for r in sample_acc)
        must([i for i,t in z]==list(range(1,int(vals['native_seq'])+1)) and [t for i,t in z]==sorted(t for i,t in z),
             'one strict observation sequence per lane')
    must(tapes['control_A1']==tapes['control_A2'] and mf['runs']['control_A1']==mf['runs']['control_A2'],'A/A exact native streams')
    must(tapes['adc2_B']==tapes['adc2_B_probe_off'] and
         files['adc2_B','native_signature.csv']==files['adc2_B_probe_off','native_signature.csv'],'observer on/off periodic signatures')
    fractions={}
    for role,c,v0 in (('adc2_B',2,333),('adc3_negative',3,444)):
        original=tapes['control_A1']; rows=tapes[role]
        add=Counter(rows)-Counter(original)
        t=[('4000000','ADC',str(c),'600'),('6000000','ADC',str(c),str(v0))]
        must(add==Counter(t) and not (Counter(original)-Counter(rows)) and [r for r in rows if r not in t]==original,'only one ADC modified')
        ev=[r for r in csvs[role,'applied_adc.csv'] if iv(r,'requested')>0]
        must([(iv(r,'channel'),iv(r,'before'),iv(r,'after'),iv(r,'requested')) for r in ev]==[(c,v0,600,4000000),(c,600,v0,6000000)]
             and all(0<=iv(r,'applied')-iv(r,'requested')<=24 for r in ev),'applied events')
        fractions[role]=ev
    independent_samples=[]
    for ev in fractions['adc3_negative']:
        sample=next(r for r in csvs['adc3_negative','adc_samples.csv'] if iv(r,'tick_sample')>=iv(ev,'applied')+400 and
                    iv(r,'command')==0xb)
        must(iv(sample,'raw10')==iv(ev,'after') and iv(sample,'tick_sample')-iv(ev,'applied')<50000,
             'ADC3 negative was actually sampled in each phase')
        independent_samples.append(sample)
    def ref(row):
        role,m=row['_role'],row['_member']
        return {'lane':role,'member':role+'/'+m,'member_sha256':mf['runs'][role]['native_outputs'][m],
                'tape_sha256':mf['runs'][role]['tape_sha256'],'line':row['line'],
                'model_tick':iv(row,next(k for k in ('tick_access','tick_sample','tick_before','applied') if k in row)),
                'row':{k:v for k,v in row.items() if k not in ('_role','_member','line')}}
    def branch(role,begin,end):
        access=csvs[role,'cpu_access.csv']; p=csvs[role,'cpu_selected_steps.csv']; s=csvs[role,'adc_samples.csv']
        reg=lambda a,k,q: [r for r in access if (r['address'],r['kind'],r['pc'])==(a,k,q)]
        direct=next(r for r in reg('463f','R','c0a8') if begin<=tv(r)<end)
        input_store=[r for r in reg('463f','W','dae4') if iv(r,'seq')<iv(direct,'seq')][-1]
        must(not any(r['address']=='463f' and r['kind']=='W' and iv(input_store,'seq')<iv(r,'seq')<iv(direct,'seq') for r in access),'overwritten ADC publication')
        sample=unique([r for r in s if r['sample_id']==input_store['adc_sample_seq_last'] and iv(r,'command')==0xa],'observed ADC2 conversion generation')
        native_adc=unique([r for r in reg('3','R','dae4') if r['step']==input_store['step'] and iv(r,'seq')+1==iv(input_store,'seq')],'actual ADC2 raw8 read')
        raw8=iv(direct,'raw')
        must(iv(sample,'seq')<iv(native_adc,'seq') and iv(sample,'raw10')>>2==iv(native_adc,'raw')==iv(input_store,'raw')==raw8,'sample/read/publish equality within dataflow')
        def next_ram(pc,address,kind,after,before):
            return unique([r for r in reg(address,kind,pc) if iv(after,'seq')<iv(r,'seq') and tv(r)<before],pc)
        def by_step(r,pc):
            return unique([o for o in p if o['step']==r['step'] and o['requested_pc']==o['executed_pc']==pc],('actual requested instruction retired',pc))
        cv=next_ram('c199','4107','R',direct,tv(direct)+1000)
        cb_write=next_ram('c2b7','cb','W',cv,tv(direct)+1400)
        c0=by_step(direct,'c0a8'); off=by_step(cv,'c199'); out=by_step(cb_write,'c2b7')
        sub=unique([r for r in p if iv(r,'step')==iv(cv,'step')+1 and r['requested_pc']==r['executed_pc']=='c19e'],'actual CB subtract')
        cb=iv(cb_write,'raw')
        must(iv(c0,'r20_after')==raw8==iv(sub,'r20_before') and
             iv(cv,'raw')==iv(off,'r26_after')==iv(sub,'r26_before')==48 and
             iv(sub,'r22_after')%256==iv(out,'r22_before')%256==iv(out,'cb_after')==cb==raw8-48,'observed in-range CB operand chain')
        call=unique([o for o in p if iv(o,'step')>iv(cb_write,'step') and iv(o,'step')-iv(cb_write,'step')<=18 and
                     o['requested_pc']==o['executed_pc']=='c316' and o['next_pc']=='363d'],'exact F20A call')
        must(iv(call,'r1a_before')==0x823a and iv(call,'descriptor_word')==0x2042 and
             iv(call,'r6e')+(iv(call,'descriptor_word')&0x1ffe)==0xf910,'F20A pointer slot')
        pub=next_ram('c319','4663','W',cb_write,tv(cb_write)+2800)
        qrow=by_step(pub,'c319')
        cd_operand=unique([r for r in reg('cd','R','36a9') if iv(call,'step')<iv(r,'step')<iv(pub,'step')],'actual CD operand')
        cb_operand=unique([r for r in reg('cb','R','36a9') if iv(call,'step')<iv(r,'step')<iv(pub,'step')],'actual CB operand')
        must(iv(cd_operand,'seq')<iv(cb_operand,'seq') and iv(cb_operand,'raw')==cb and iv(cd_operand,'raw')==66
             and not any(r['address']=='cb' and r['kind']=='W' and iv(cb_write,'seq')<iv(r,'seq')<iv(cb_operand,'seq') for r in access),
             'latest exact CB within the same map call')
        cda,cba=by_step(cd_operand,'36a9'),by_step(cb_operand,'36a9')
        must(iv(cda,'r50_before')==0xcd and iv(cba,'r50_before')==0xcb and iv(cda,'r1a_before')==iv(cba,'r1a_before')==0x823c,
               'actual map operand addressing')
        map_expected=map_q(table,66,cb);q8=map_expected['result_q8_8_raw'];y=iv(pub,'raw')
        must(q8==iv(qrow,'r48_before') and q8>>8==iv(qrow,'r49_before')==iv(qrow,'4663_after')==y,'independent stock Q8.8 and publication')
        read=next_ram('c56c','4663','R',pub,tv(pub)+5200)
        must(by_step(read,'c56c')['4663_before']==read['raw']==pub['raw'] and
             not any(r['address']=='4663' and r['kind']=='W' and iv(pub,'seq')<iv(r,'seq')<iv(read,'seq') for r in access),'actual first transfer of resulting 4663')
        return {'sample_raw10':iv(sample,'raw10'),'463f_raw8':raw8,'cb_raw8':cb,'cd_raw8':66,'r48_q8_8_raw':q8,'4663_raw8':y,
                'map_calculation':map_expected,
                'witness':{k:ref(v) for k,v in [('adc_sample_consumed',sample),('DAE4_register_read',native_adc),('DAE4_463F_write',input_store),
                 ('C0A8_463F_read',direct),('C0A8_retire',c0),('C199_4107_read',cv),('C19E_subtract',sub),('C2B7_CB_write',cb_write),
                 ('C316_F20A_call',call),('F20A_CD_operand',cd_operand),('F20A_CB_operand',cb_operand),('C319_4663_write',pub),
                 ('C319_retire_Q',qrow),('C56C_4663_read',read)]}}
    checked={}
    configs={
      'base_A':('control_A1',4000000,4200000),
      'repeat_A':('control_A2',4000000,4200000),
      'changed_B':('adc2_B',4000000,4200000),
      'return_A':('adc2_B',6000000,6200000),
      'independent_ADC3':('adc3_negative',4000000,4200000)}
    for n,(l,b,e) in configs.items():
        checked[n]=branch(l,b,e)
        got=tuple(checked[n][k] for k in ('sample_raw10','463f_raw8','cb_raw8','r48_q8_8_raw','4663_raw8'))
        must(got==((600,150,102,29807,116) if n=='changed_B' else (333,83,35,18260,71)),('unexpected lane outcome',n,got))
    effects={}
    for role in ROLES[:4]:
        acc=csvs[role,'cpu_access.csv']; pr=csvs[role,'cpu_selected_steps.csv']
        causal=[]
        for w in acc:
            if w['pc']!='c5cc' or w['address']!='455a' or w['kind']!='W': continue
            must(role=='adc2_B' and w['raw']=='3285' and w['width_model']=='16','C5CC weak or unexpected')
            at=acc.index(w)
            dynamic=[r for r in acc[at+1:] if r['address']=='455a']
            q,z=dynamic[:2]
            must((q['kind'],q['pc'],q['raw'],z['kind'],z['pc'],z['raw'])==('R','e4bc','3285','W','e4da','0'),'read before clear, no substituted pending')
            e=unique([r for r in pr if r['step']==q['step'] and r['requested_pc']==r['executed_pc']=='e4bc'],'executed read, not proposed PC')
            final=unique([r for r in pr if iv(e,'step')<iv(r,'step')<iv(z,'step') and r['requested_pc']==r['executed_pc']=='e4d5'],'actual final RAW publication')
            must(iv(e,'r42_after')-iv(e,'r42_before')==3285 and iv(final,'44d8_after')==iv(e,'r42_after'),'actual pending effect')
            causal.append({'write':ref(w),'read':ref(q),'consumer_step':ref(e),'output':ref(final),'clear':ref(z)})
        must(len(causal)==(2 if role=='adc2_B' else 0),'isolated rising-edge response')
        effects[role]=causal
    must([x['write']['model_tick'] for x in effects['adc2_B']]==[4036874,4121372],'historical up-step anchor match')
    def strict_ref(expected, candidate):
        for k in ('lane','member','member_sha256','tape_sha256','line','model_tick','row'):
            must(expected[k]==candidate[k],('SOURCE_IDENTITY_OR_EXACT_ROW',k))
    bad=[]
    a,b=(checked[n]['witness'] for n in ('base_A','changed_B'))
    candidates=[]
    aliased=checked['repeat_A']['witness']['C0A8_463F_read']
    must(a['C0A8_463F_read']['row']==aliased['row'],'strong equal value in same profile/clock')
    candidates.append(('same_value_wrong_run',a['C0A8_463F_read'],aliased))
    t=b['C0A8_463F_read']['model_tick']
    old=next(r for r in csvs['adc2_B','cpu_access.csv'] if r['pc']=='dae4' and r['address']=='463f' and r['raw']=='150' and 4000000<=tv(r)<t)
    must(tv(old)<b['DAE4_463F_write']['model_tick'] and ref(old)['row']['raw']==b['DAE4_463F_write']['row']['raw'],'strong overwritten same RAW')
    candidates.append(('same_value_overwritten_adc',b['DAE4_463F_write'],ref(old)))
    miss=copy.deepcopy(b['F20A_CB_operand']);miss['model_tick']+=1
    candidates.append(('same_run_wrong_tick',b['F20A_CB_operand'],miss))
    swapped=copy.deepcopy(b['C316_F20A_call']);swapped['row']['executed_pc']='8014'
    candidates.append(('proposed_pc_without_executed_instruction',b['C316_F20A_call'],swapped))
    for key,exp,fake in candidates:
        try: strict_ref(exp,fake)
        except ValueError as e: bad.append({'test':key,'status':'REJECTED','reason':str(e)})
        else: raise ValueError('false positive: '+key)
    return {'schema':'motronic.tps01.stock_b25_witness.v1','status':'PASS_FRESH_STOCK_VM_EXACT_ADC2_THROUGH_F20A_AND_ADDITIVE',
            'physical_status':'FUNCTIONAL_TPS_BINDING_DOCUMENTED_WIRING_AND_VIRTUAL_DIAGNOSTIC_CORROBORATE_NOT_ELECTRICALLY_MEASURED',
            'firmware_profile':{'rom_sha256':ROM,'mask_sha256':MASK},'source_manifest_sha256':sha(mf_bytes),
            'units':'MODEL_TICKS_AND_RAW_ONLY','physical_voltage_angle_rpm_injector_duration':'NOT_DERIVED',
            'map':{'address_hex':'F20A','exact_byte_span_sha256':MAP_SHA,'descriptor_hex':'823A','pointer_slot_hex':'F910',
                   'cd_axis':'CD_RAW8','cb_axis':'CB_RAW8','hex_span_half_open':['F20A','F245'],'read_only':True},
            'applied_adc_inputs':{k:[ref(r) for r in v] for k,v in fractions.items()},'independent_ADC3_conversions':[ref(r) for r in independent_samples],
            'points':checked,'transient_model_fuel_addition':effects,'negative_exact_joins':bad,
            'restrictions':['OBSERVATION_OF_UNCHANGED_STOCK_IN_VIRTUAL_MODEL','NO_PHYSICAL_TOOL_OR_ONLINE_INTERFACE','NO_STUDIO_RELEASE_CHANGE']}
if __name__=='__main__':
    if len(sys.argv) not in (2,3):raise SystemExit('verify_tps01.py CAPTURE_DIR [EXACT_LOCAL_STOCK_ROM]')
    print(json.dumps(verify(Path(sys.argv[1]),Path(sys.argv[2]) if len(sys.argv)>2 else None),indent=2))

