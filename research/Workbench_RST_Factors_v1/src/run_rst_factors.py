#!/usr/bin/env python3
"""Work through eight host-only digital clock/P23 conditions on unchanged R3 B25.
No physical interface, no protocol workaround, no calibration/firmware changes.
"""
import argparse,collections,csv,itertools,json,pathlib,re,subprocess,tempfile
from factor_runtime import ROOT,ENV,J,S,install_probe,pins,capture
CASES=('000','100','010','001','110','101','011','111','000','111')
DURATION='8 named diagnostic reads after standard digital wake; before-key faults preserved'
def E(ok,msg):
    if not ok:raise ValueError(msg)
def summary(directory,result,case):
    log=(directory/'native.log').read_text(encoding='ascii').splitlines()
    factors=[r.split(',')[1:] for r in log if r.startswith('FACTOR,')];E(factors==[[case,
    '121500' if case[0]=='1' else '183000','1500' if case[1]=='1' else '3000',
    '43' if case[2]=='1' else '3','5000' if case[2]=='1' else '7500']],'EXACT_FACTOR_SCOPE')
    under=[list(map(int,r.split(',')[1:])) for r in log if r.startswith('HSI_OVERVIEW,')];E(len(under)==1,'NATIVE_QUEUE_WITNESS')
    h=dict(zip(('max_fifo_entries_without_holding_latch','holding_latch_observed','max_delayed_capture_bit','dropped_captures','short_edges','generated_crank_events'),under[0]))
    trail=[]
    for raw in [q for q in log if q.startswith('RST_PATH,')]:
        s,a,b,orig,actual,after,n,m,held,p,drop,latched,cmp_operand=map(int,raw.split(',')[1:])
        trail.append({'idx':s,'t_start':a,'t_end':b,'planned_pc':f'{orig:04X}','executed_pc':f'{actual:04X}',
                      'pc_after':f'{after:04X}','fifo_before':n,'fifo_after':m,'hsi_latch_valid':held,'p23':p,'drops':drop,
                      'executed_pc_source':'core_reset_pc_latch' if latched else 'core_ppc_after_instruction',
                      'stock_BDF3_named_compare_operand_RAW8':None if cmp_operand<0 else cmp_operand})
    rows=result['dme31_status_observations']; fault=result['failure'];det=fault.get('model_fault_detail') if fault else None
    if det and det['reset']:
        E(len(trail)==24 and det['stock_RST_PC_hex']==trail[-1]['executed_pc'] and det['tick']==trail[-1]['t_end'],'EXACT_EXECUTED_RST_AND_CLOCK')
        E(all(b['idx']==a['idx']+1 and b['t_start']==a['t_end'] for a,b in zip(trail,trail[1:])),'CONTIGUOUS_INSTRUCTION_WITNESS')
        E(h['max_fifo_entries_without_holding_latch']>=max(max(p['fifo_before'],p['fifo_after']) for p in trail),'QUEUE_COUNTER_BOUND')
    if result['status']=='PASS':
        E(not trail and len(rows)==8 and result['native_close_tick'] and result['native_end'].endswith('ROM_UNCHANGED,MASK_UNCHANGED'),'POSITIVE_NARROW_CLOSE')
    d={'condition':case,'first_crank_stimulus_tick':int(factors[0][1]),'nominal_half_slot_ticks':int(factors[0][2]),
       'phase_pulse_half_slot_and_length_ticks':list(map(int,factors[0][3:])),
       'status':result['status'],'read_count':len(rows),'native_close_tick':result['native_close_tick'],'failure':fault,'queue':h,
       'reset_path_last_24':trail,'sha_run_json':S((directory/'run.json').read_bytes()),'wire_sha256':result['wire_sha256'],
       'native_log_sha256':S((directory/'native.log').read_bytes())}
    (directory/'factor_result.json').write_bytes(J(d))
    return d
def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('new_output_directory',type=pathlib.Path)
    p.add_argument('--quick-anchors',action='store_true',help='only initial good 000 and historical bad 111')
    a=p.parse_args(); out=a.new_output_directory.resolve();out.mkdir(exist_ok=False,mode=0o700)
    install_probe();scale=pins(); z={}
    ids=collections.Counter()
    with tempfile.TemporaryDirectory(prefix='stock_rst_virtual_factor_') as t:
        exe=pathlib.Path(t)/'stock_model_factor'
        subprocess.run(['/usr/bin/g++','-O2','-fwrapv','-std=c++17',str(ROOT/'stock_405_host_factor.cpp'),'-o',str(exe)],check=True,cwd=ROOT,env=ENV,timeout=40)
        for case in (('000','111') if a.quick_anchors else CASES):
            ids[case]+=1;k=f'{case}_A{ids[case]}'
            val=capture(out,k,exe,scale,'phase_fixed_from_reset',feedback=False,count=8,case_key=case)
            d=summary(out/k,val,case);z[k]=d
            trail=d['reset_path_last_24']
            print(json.dumps({'case':k,'status':d['status'],'read_count':d['read_count'],'failure':d['failure'],
                  'queue':d['queue'],'after_exec':[(r['executed_pc'],r['pc_after']) for r in trail[-4:]]}),flush=True)
    a0=z['000_A1'];old=z['111_A1'];reason=old['failure']['model_fault_detail']
    E(a0['status']=='PASS' and a0['read_count']==8,'BASELINE_000_UNCHANGED_STOCK_NARROW_PASS')
    E(reason['tick']==22140262 and reason['stock_RST_PC_hex']=='BD9E' and old['read_count']==0,'ORIGINAL_VIRTUAL_PHASE_PRELUDE_FAIL_REPRODUCED')
    if not a.quick_anchors:
        E(z['000_A1']==z['000_A2'] and z['111_A1']==z['111_A2'],'DETERMINISTIC_ANCHOR_OUTCOMES')
    contrasts={}
    for i,key in enumerate(('first_generator_epoch','period','P23_pulse_position_and_width')):
        pairs=[]
        for tail in itertools.product('01',repeat=2):
            s=list(tail);s.insert(i,'0');a1=''.join(s);s[i]='1';a2=''.join(s)
            if a1+'_A1' in z and a2+'_A1'in z:pairs.append((a1,a2,z[a1+'_A1']['status'],z[a2+'_A1']['status']))
        contrasts[key]=pairs
    with (out/'factor_results.csv').open('w',encoding='ascii',newline='') as f:
        vf=csv.writer(f);vf.writerow(('case','first_model_tick','half_period','P23_window_start_index','P23_width','native_named_read_count',
            'native_close_tick','status','rst_instruction_PC','rst_model_tick','max_capture_fifo','drops','watchdog','last_nested_fail_stage','run_sha256'))
        for k,y in z.items():
            fd=y['failure']; m=fd.get('model_fault_detail',{}) if fd else {}
            vf.writerow((k,y['first_crank_stimulus_tick'],y['nominal_half_slot_ticks'],*y['phase_pulse_half_slot_and_length_ticks'],y['read_count'],
             y['native_close_tick'],y['status'],m.get('stock_RST_PC_hex'),m.get('tick'),y['queue']['max_fifo_entries_without_holding_latch'],
             y['queue']['dropped_captures'],m.get('watchdog'),fd.get('state_before_invalidation') if fd else None,y['sha_run_json']))
    receipt={'status':'CRT_FACTOR_ANCHORS_PROVEN' if a.quick_anchors else 'CRT_FACTOR_SET_AND_REPEATS_PROVEN',
       'scope':'VIRTUAL_STOCK_B25_ONLY; NO PHYSICAL_ADS; NO ADDRESS_OR_WRITE_FUNCTIONS',
       'first_factor_meaning':'moves epoch of paired virtual generator; does not edit already queued edges',
       'phase_factor_meaning':'whole P23 pulse recipe: width plus half-slot offset; not separate phase metrics',
       'same_engine_input_policy':'same pinned tape, fixed digital wake, fixed crank for all test cases, held plant controls/no spark-feedback, full named statuses only',
       'span':DURATION,'contrasts':contrasts,'cases':z}
    (out/'receipt.json').write_bytes(J(receipt))
    print(json.dumps({'status':receipt['status'],'sha_receipt':S((out/'receipt.json').read_bytes()),'contrasts':contrasts}))
if __name__=='__main__':main()
